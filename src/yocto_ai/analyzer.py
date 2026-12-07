from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from yocto_ai.models import (
    BuildConfigInfo,
    GitInfo,
    LayerInfo,
    ProjectAnalysis,
    RecipeInfo,
)

MAX_SCAN_DEPTH = 6
MAX_RECIPE_SAMPLES = 80
MAX_LAYER_RECIPE_SAMPLES = 20
SKIP_DIRS = {
    ".git", ".repo", "tmp", "sstate-cache", "downloads",
    "node_modules", ".venv", "__pycache__",
}
RECIPE_SKIP_DIRS = SKIP_DIRS | {"build"}


def read_text(path: Path) -> str:
    try:
        if path.stat().st_size > 2_000_000:
            return ""
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def all_assignments(text: str, key: str) -> list[str]:
    """Read simple BitBake assignments without evaluating BitBake syntax."""
    lines = [line for line in text.splitlines()
             if not line.lstrip().startswith("#")]
    clean = "\n".join(lines)
    pattern = re.compile(
        rf"^\s*{re.escape(key)}(?:\s*:[\w.+-]+)?\s*(?:\?=|:=|\+=|\.=|=)\s*(.*?)\s*$",
        re.MULTILINE,
    )
    values = []
    for value in pattern.findall(clean):
        value = value.strip().rstrip("\\").strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if value:
            values.append(value)
    return values


def assignment(text: str, key: str) -> str | None:
    values = all_assignments(text, key)
    return values[-1] if values else None


def words(value: str | None) -> list[str]:
    if not value:
        return []
    return [
        item for item in re.split(r"\s+", value.strip())
        if item and not item.startswith("${")
    ]


def git_info(path: Path) -> GitInfo:
    def git(*args: str) -> str | None:
        try:
            result = subprocess.run(
                ["git", "-C", str(path), *args],
                capture_output=True, text=True, timeout=3, check=False,
            )
            return result.stdout.strip() if result.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired):
            return None

    if not git("rev-parse", "--show-toplevel"):
        return GitInfo(is_git_repository=False)
    remotes = git("remote") or ""
    return GitInfo(
        is_git_repository=True,
        branch=git("branch", "--show-current") or None,
        commit=git("rev-parse", "--short", "HEAD"),
        remote_names=[line for line in remotes.splitlines() if line],
    )


def find_bblayers(root: Path) -> list[Path]:
    found: list[Path] = []
    root_depth = len(root.parts)

    def walk(directory: Path) -> None:
        if len(directory.parts) - root_depth > MAX_SCAN_DEPTH:
            return
        try:
            entries = list(directory.iterdir())
        except OSError:
            return
        for entry in entries:
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir():
                    if entry.name not in SKIP_DIRS:
                        walk(entry)
                elif entry.name == "bblayers.conf" and entry.parent.name == "conf":
                    found.append(entry)
            except OSError:
                continue

    walk(root)
    return sorted(found)


def configured_layer_paths(text: str) -> list[str]:
    """Extract path tokens from the quoted BBLAYERS value."""
    match = re.search(
        r"^\s*BBLAYERS(?:\s*:[\w.+-]+)?\s*(?:\?=|:=|\+=|=)\s*(['\"])(.*?)\1",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if not match:
        return []
    block = match.group(2)
    result = []
    for token in block.split():
        token = token.strip().rstrip("\\").strip()
        if token and (token.startswith("/") or token.startswith("./")
                      or token.startswith("../") or "${TOPDIR}" in token):
            result.append(token)
    return result


def mount_roots() -> list[Path]:
    roots = []
    configured = os.getenv("YOCTO_MOUNT_ROOTS", "/mnt/yocto-ubuntu")
    for item in configured.split(os.pathsep):
        if item.strip():
            roots.append(Path(item.strip()).expanduser())
    # Common WSL shared mount locations; only existing directories are considered.
    wsl_root = Path("/mnt/wsl")
    if wsl_root.is_dir():
        try:
            roots.extend(p for p in wsl_root.iterdir() if p.is_dir())
        except OSError:
            pass
    return roots


def resolve_configured_path(raw: str, build_dir: Path) -> Path:
    expanded = raw.replace("${TOPDIR}", str(build_dir))
    candidate = Path(expanded)
    if not candidate.is_absolute():
        candidate = build_dir / candidate
    if candidate.exists():
        return candidate.resolve()

    # An absolute path from another WSL distribution (e.g. /home/user/...)
    # can be resolved below the mounted distribution root.
    if candidate.is_absolute():
        relative = Path(*candidate.parts[1:])
        for mount_root in mount_roots():
            mapped = mount_root / relative
            if mapped.exists():
                return mapped.resolve()

    return candidate


def layer_metadata(layer_path: Path) -> tuple[str | None, int | None, list[str], list[str]]:
    layer_conf = layer_path / "conf" / "layer.conf"
    text = read_text(layer_conf)
    if not text:
        return None, None, [], []

    collections = []
    for value in all_assignments(text, "BBFILE_COLLECTIONS"):
        collections.extend(words(value))
    collection = collections[-1] if collections else None

    priority = None
    dependencies: list[str] = []
    series: list[str] = []
    if collection:
        priority_value = assignment(text, f"BBFILE_PRIORITY_{collection}")
        try:
            priority = int(priority_value) if priority_value else None
        except ValueError:
            priority = None
        dependencies = words(assignment(text, f"LAYERDEPENDS_{collection}"))
        series = words(assignment(text, f"LAYERSERIES_COMPAT_{collection}"))

    return collection, priority, dependencies, series


def scan_layer_recipes(layer_path: Path) -> tuple[int, int, list[str], list[RecipeInfo]]:
    recipe_files: list[Path] = []
    append_files: list[Path] = []

    for current, dirs, files in os.walk(layer_path):
        dirs[:] = [d for d in dirs if d not in RECIPE_SKIP_DIRS and not d.startswith(".")]
        for filename in files:
            full = Path(current) / filename
            if filename.endswith(".bb"):
                recipe_files.append(full)
            elif filename.endswith(".bbappend"):
                append_files.append(full)

    recipe_files.sort()
    append_files.sort()
    names = [p.name[:-3] for p in recipe_files[:MAX_LAYER_RECIPE_SAMPLES]]
    samples: list[RecipeInfo] = []
    for recipe in recipe_files[:MAX_RECIPE_SAMPLES]:
        content = read_text(recipe)
        depends = []
        rdepends = []
        for value in all_assignments(content, "DEPENDS"):
            depends.extend(words(value))
        for value in all_assignments(content, "RDEPENDS"):
            rdepends.extend(words(value))
        samples.append(RecipeInfo(
            name=recipe.name[:-3],
            file=str(recipe),
            depends=sorted(set(depends)),
            rdepends=sorted(set(rdepends)),
        ))

    return len(recipe_files), len(append_files), names, samples


def analyze_layer(raw_path: str, build_dir: Path) -> tuple[LayerInfo, list[RecipeInfo]]:
    resolved = resolve_configured_path(raw_path, build_dir)
    exists = resolved.is_dir()
    if not exists:
        return LayerInfo(
            name=Path(raw_path.rstrip("/")).name or raw_path,
            configured_path=raw_path,
            resolved_path=str(resolved),
            exists=False,
        ), []

    collection, priority, dependencies, series = layer_metadata(resolved)
    recipe_count, append_count, recipe_samples, recipes = scan_layer_recipes(resolved)
    return LayerInfo(
        name=resolved.name,
        configured_path=raw_path,
        resolved_path=str(resolved),
        exists=True,
        collection=collection,
        priority=priority,
        layer_dependencies=dependencies,
        series_compat=series,
        recipe_count=recipe_count,
        append_count=append_count,
        recipe_samples=recipe_samples,
    ), recipes


def analyze_project(project_path: str) -> ProjectAnalysis:
    try:
        root = Path(project_path).expanduser().resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"Project path cannot be accessed: {exc}") from exc
    if not root.is_dir():
        raise ValueError("Project path must be a directory")

    configs = []
    warnings = []
    for bblayers_file in find_bblayers(root):
        build_dir = bblayers_file.parent.parent
        bblayers_text = read_text(bblayers_file)
        local_conf = bblayers_file.parent / "local.conf"
        local_text = read_text(local_conf) if local_conf.exists() else ""

        install_values = all_assignments(local_text, "IMAGE_INSTALL")
        packages = sorted(set(
            item for value in install_values for item in words(value)
        ))

        layer_details: list[LayerInfo] = []
        all_recipes: list[RecipeInfo] = []
        for raw_layer in configured_layer_paths(bblayers_text):
            detail, recipes = analyze_layer(raw_layer, build_dir)
            layer_details.append(detail)
            all_recipes.extend(recipes)
            if not detail.exists:
                warnings.append(
                    f"Configured layer '{raw_layer}' could not be found. "
                    "Check its path or configure YOCTO_MOUNT_ROOTS."
                )

        # Keep the existing `layers: list[str]` API while adding richer details.
        configs.append(BuildConfigInfo(
            build_dir=str(build_dir),
            bblayers_conf=str(bblayers_file),
            local_conf=str(local_conf) if local_conf.exists() else None,
            machine=assignment(local_text, "MACHINE"),
            distro=assignment(local_text, "DISTRO"),
            image_install=packages,
            layers=[layer.name for layer in layer_details],
            layer_details=layer_details,
            recipe_count=sum(layer.recipe_count for layer in layer_details),
            append_count=sum(layer.append_count for layer in layer_details),
            recipe_samples=all_recipes[:MAX_RECIPE_SAMPLES],
        ))

    if not configs:
        warnings.append(
            "No conf/bblayers.conf found within scan depth. "
            "Select a workspace containing a Yocto build directory."
        )
    kind = "yocto_workspace" if configs else "directory"
    if (root / "oe-init-build-env").exists() or (root / "meta").is_dir():
        kind = "yocto_source_or_workspace"

    return ProjectAnalysis(
        project_path=str(root),
        project_name=root.name,
        detected_kind=kind,
        git=git_info(root),
        build_configs=configs,
        warnings=warnings,
    )

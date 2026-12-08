from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from yocto_ai.models import BuildConfigInfo, GitInfo, LayerInfo, ProjectAnalysis

MAX_SCAN_DEPTH = 6
SKIP_DIRS = {
    ".git", ".repo", "tmp", "sstate-cache", "downloads",
    "node_modules", ".venv", "__pycache__", "bitbake",
    "documentation", "scripts", "oe-init-build-env",
}
LAYER_SOURCE_DIRS = {
    "meta", "meta-poky", "meta-yocto-bsp", "meta-openembedded",
    "meta-security", "meta-virtualization",
}


def read_text(path: Path) -> str:
    try:
        if path.stat().st_size > 2_000_000:
            return ""
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def all_assignments(text: str, key: str) -> list[str]:
    """Read simple BitBake assignments without evaluating BitBake syntax."""
    lines = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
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
    return [item for item in re.split(r"\s+", value.strip()) if item and not item.startswith("${")]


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
    """Find build configs without recursively walking Yocto source layers."""
    found: list[Path] = []
    root_depth = len(root.parts)

    # Common layouts: project root is a build directory or a Poky root.
    for candidate in (root / "conf" / "bblayers.conf", root / "build" / "conf" / "bblayers.conf"):
        if candidate.is_file():
            found.append(candidate)
    if found:
        return sorted(set(found))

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
                    if entry.name in SKIP_DIRS or entry.name in LAYER_SOURCE_DIRS or entry.name.startswith("meta-"):
                        continue
                    walk(entry)
                elif entry.name == "bblayers.conf" and entry.parent.name == "conf":
                    found.append(entry)
            except OSError:
                continue

    walk(root)
    return sorted(set(found))


def configured_layer_paths(text: str) -> list[str]:
    """Extract path tokens from the quoted BBLAYERS value."""
    match = re.search(
        r"^\s*BBLAYERS(?:\s*:[\w.+-]+)?\s*(?:\?=|:=|\+=|=)\s*(['\"])(.*?)\1",
        text, re.MULTILINE | re.DOTALL,
    )
    if not match:
        return []
    result = []
    for token in match.group(2).split():
        token = token.strip().rstrip("\\").strip()
        if token and (token.startswith("/") or token.startswith("./") or token.startswith("../") or "${TOPDIR}" in token):
            result.append(token)
    return result


def mount_roots() -> list[Path]:
    roots = []
    configured = os.getenv("YOCTO_MOUNT_ROOTS", "/mnt/yocto-ubuntu")
    for item in configured.split(os.pathsep):
        if item.strip():
            roots.append(Path(item.strip()).expanduser())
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
    if candidate.is_absolute():
        relative = Path(*candidate.parts[1:])
        for mount_root in mount_roots():
            mapped = mount_root / relative
            if mapped.exists():
                return mapped.resolve()
    return candidate


def layer_metadata(layer_path: Path) -> tuple[str | None, int | None, list[str], list[str]]:
    """Read only conf/layer.conf; do not recursively scan recipes."""
    text = read_text(layer_path / "conf" / "layer.conf")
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


def analyze_layer(raw_path: str, build_dir: Path) -> tuple[LayerInfo, list]:
    """Resolve one layer and read metadata; recipe indexing is separate."""
    resolved = resolve_configured_path(raw_path, build_dir)
    if not resolved.is_dir():
        return LayerInfo(
            name=Path(raw_path.rstrip("/")).name or raw_path,
            configured_path=raw_path,
            resolved_path=str(resolved),
            exists=False,
        ), []
    collection, priority, dependencies, series = layer_metadata(resolved)
    return LayerInfo(
        name=resolved.name,
        configured_path=raw_path,
        resolved_path=str(resolved),
        exists=True,
        collection=collection,
        priority=priority,
        layer_dependencies=dependencies,
        series_compat=series,
        recipe_count=0,
        append_count=0,
        recipe_samples=[],
    ), []


def analyze_project(project_path: str) -> ProjectAnalysis:
    """Perform fast, metadata-only project discovery."""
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
        packages = sorted(set(item for value in install_values for item in words(value)))

        layer_details = []
        for raw_layer in configured_layer_paths(bblayers_text):
            detail, _ = analyze_layer(raw_layer, build_dir)
            layer_details.append(detail)
            if not detail.exists:
                warnings.append(
                    f"Configured layer '{raw_layer}' could not be found. Check its path or configure YOCTO_MOUNT_ROOTS."
                )

        configs.append(BuildConfigInfo(
            build_dir=str(build_dir),
            bblayers_conf=str(bblayers_file),
            local_conf=str(local_conf) if local_conf.exists() else None,
            machine=assignment(local_text, "MACHINE"),
            distro=assignment(local_text, "DISTRO"),
            image_install=packages,
            layers=[layer.name for layer in layer_details],
            layer_details=layer_details,
            recipe_count=0,
            append_count=0,
            recipe_samples=[],
        ))

    if not configs:
        warnings.append(
            "No conf/bblayers.conf found within scan depth. Select a workspace containing a Yocto build directory."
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

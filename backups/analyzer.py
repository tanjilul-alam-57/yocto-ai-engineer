from __future__ import annotations

import re
import subprocess
from pathlib import Path

from yocto_ai.models import BuildConfigInfo, GitInfo, ProjectAnalysis

MAX_SCAN_DEPTH = 6
SKIP_DIRS = {".git", ".repo", "tmp", "sstate-cache", "downloads",
             "node_modules", ".venv", "__pycache__"}


def read_text(path: Path) -> str:
    try:
        if path.stat().st_size > 2_000_000:
            return ""
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def assignment(text: str, key: str) -> str | None:
    """Extract simple assignments; never evaluate BitBake/Python syntax."""
    lines = [line for line in text.splitlines()
             if not line.lstrip().startswith("#")]
    clean = "\n".join(lines)
    pattern = re.compile(
        rf"^\s*{re.escape(key)}(?:\s*:[\w.+-]+)?\s*(?:\?=|:=|\+=|\.=|=)\s*(.*?)\s*$",
        re.MULTILINE,
    )
    matches = pattern.findall(clean)
    if not matches:
        return None
    value = matches[-1].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        value = value[1:-1]
    return value or None


def quoted_values(value: str | None) -> list[str]:
    if not value:
        return []
    matches = re.findall(r'"([^"]+)"|\'([^\']+)\'', value)
    return [first or second for first, second in matches]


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


def layer_names(text: str, build_dir: Path) -> list[str]:
    # BBLAYERS is commonly a multiline quoted value. Extract quoted tokens
    # from the file and retain only entries that look like layer paths.
    raw_paths = []
    for quoted_block in quoted_values(text):
        for token in quoted_block.split():
            token = token.rstrip("\\\\")
            if "${TOPDIR}" in token or token.startswith(("../", "./", "/")):
                raw_paths.append(token)
    names = []
    for raw in raw_paths:
        candidate = raw.replace("${TOPDIR}", str(build_dir))
        if "${" in candidate:
            names.append(raw)
            continue
        path = Path(candidate)
        if not path.is_absolute():
            path = (build_dir / path).resolve()
        names.append(path.name or raw)
    return names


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

        install = assignment(local_text, "IMAGE_INSTALL") or ""
        packages = sorted({
            item for item in re.split(r"\s+", install.strip())
            if item and not item.startswith("${")
        })
        configs.append(BuildConfigInfo(
            build_dir=str(build_dir),
            bblayers_conf=str(bblayers_file),
            local_conf=str(local_conf) if local_conf.exists() else None,
            machine=assignment(local_text, "MACHINE"),
            distro=assignment(local_text, "DISTRO"),
            image_install=packages,
            layers=layer_names(bblayers_text, build_dir),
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

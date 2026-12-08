
from __future__ import annotations

import difflib
import re
import threading
import uuid

from pathlib import Path, PurePosixPath

from yocto_ai.analyzer import analyze_project
from yocto_ai.ollama_client import ask_model
from yocto_ai.recipe_index import build_recipe_generation_context


MAX_BYTES = 200_000

ALLOWED = {
    ".bb", ".bbappend", ".conf", ".cpp", ".c",
    ".h", ".hpp", ".cmake", ".txt", ".service",
    ".qml", ".json", ".yaml", ".yml"
}

_PENDING: dict[str, dict] = {}
_LOCK = threading.Lock()


def _layers(project_path: str):
    """Analyze the project and return its configured layers."""

    analysis = analyze_project(project_path)

    layers = {}

    for config in analysis.build_configs:
        for layer in config.layer_details:
            if layer.exists:
                layers[layer.name] = Path(
                    layer.resolved_path
                ).resolve(strict=True)

    if not layers:
        raise ValueError(
            "No existing configured Yocto layers were found"
        )

    return analysis, layers


def _within(path: Path, root: Path) -> bool:
    """Check whether path is inside root."""

    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def inspect_workspace_file(
    project_path: str,
    file_path: str
) -> dict:

    analysis, layers = _layers(project_path)

    candidate = Path(file_path).expanduser()

    if not candidate.is_absolute():
        raise ValueError(
            "file_path must be an absolute path"
        )

    try:
        path = candidate.resolve(strict=True)
    except OSError as exc:
        raise ValueError(
            f"Cannot resolve file: {exc}"
        ) from exc

    roots = [
        Path(analysis.project_path).resolve(),
        *layers.values()
    ]

    if not any(_within(path, root) for root in roots):
        raise ValueError(
            "File is outside the selected project and configured layers"
        )

    if not path.is_file() or (
        path.suffix.lower() not in ALLOWED
        and path.name != "CMakeLists.txt"
    ):
        raise ValueError(
            "Unsupported file or not a regular file"
        )

    size = path.stat().st_size

    with path.open(
        "r",
        encoding="utf-8",
        errors="replace"
    ) as f:
        content = f.read(MAX_BYTES + 1)

    return {
        "file_path": str(path),
        "size_bytes": size,
        "content": content[:MAX_BYTES],
        "truncated": (
            size > MAX_BYTES
            or len(content) > MAX_BYTES
        )
    }


def _target(
    project_path: str,
    layer_name: str,
    relative_path: str,
    layers: dict | None = None
):
    """
    Validate a new file target.

    If layers are supplied, reuse them instead of
    analyzing the project again.
    """

    if layers is None:
        _, layers = _layers(project_path)

    if layer_name not in layers:
        raise ValueError(
            f"{layer_name!r} is not an existing configured layer"
        )

    rel = PurePosixPath(relative_path)

    if (
        rel.is_absolute()
        or not rel.parts
        or any(p in ("", ".", "..") for p in rel.parts)
    ):
        raise ValueError(
            "relative_path must be a safe path inside the selected layer"
        )

    if "\\" in relative_path or ":" in relative_path:
        raise ValueError(
            "Unsupported path characters"
        )

    root = layers[layer_name]

    target = root.joinpath(*rel.parts)

    if (
        target.suffix.lower() not in ALLOWED
        and target.name != "CMakeLists.txt"
    ):
        raise ValueError(
            "File extension is not enabled for M4 generation"
        )

    try:
        parent = target.parent.resolve(strict=True)
    except OSError as exc:
        raise ValueError(
            "Target parent directory must already exist"
        ) from exc

    if not _within(parent, root):
        raise ValueError(
            "Target directory resolves outside selected layer"
        )

    if target.exists() or target.is_symlink():
        raise ValueError(
            "Target already exists; this milestone creates new files only"
        )

    return target


def propose_new_file(
    project_path: str,
    layer: str,
    relative_path: str,
    instruction: str
):
    """
    Generate a new file proposal using Ollama.

    Project analysis is performed only once.
    No file is written at this stage.
    """

    # Analyze the project once.
    analysis, layers = _layers(project_path)

    # Reuse the already discovered layers.
    target = _target(
        project_path,
        layer,
        relative_path,
        layers
    )

    system = """You are Yocto AI Engineer.
Generate exactly the complete contents of ONE new text file.

Return file contents only, with no Markdown fences or preamble.

Do not claim to write files, run BitBake, or test anything.
Do not invent URLs, checksums, source files, dependencies,
or project facts.

Use conservative placeholders/comments when information is missing.
A human will review the content before it can be written.
"""

    prompt = (
        f"Project: {analysis.project_name}\n"
        f"Layer: {layer}\n"
        f"Target relative path: {relative_path}\n"
        f"Instruction:\n{instruction}\n"
        "Generate the complete file contents."
    )

    # Generate content using the local Ollama model.
    recipe_context = build_recipe_generation_context(project_path, layer, instruction, limit=3)
    prompt += "\n\nEXISTING PROJECT RECIPE CONTEXT:\n" + recipe_context
    content = ask_model(system, prompt).strip()

    # Remove Markdown code fences if the model adds them.
    if content.startswith("```"):
        content = re.sub(
            r"^```[^\n]*\n",
            "",
            content
        )

        content = re.sub(
            r"\n```$",
            "",
            content
        ).strip()

    if not content:
        raise RuntimeError(
            "The model returned an empty file"
        )

    if len(content.encode("utf-8")) > MAX_BYTES:
        raise ValueError(
            "Generated file exceeds 200 KB"
        )

    # Generate a unified diff for user review.
    diff = "".join(
        difflib.unified_diff(
            [],
            content.splitlines(keepends=True),
            fromfile="/dev/null",
            tofile=str(target)
        )
    )

    proposal_id = uuid.uuid4().hex

    summary = f"Create {relative_path} in {layer}"

    record = {
        "proposal_id": proposal_id,
        "project_path": project_path,
        "layer": layer,
        "relative_path": relative_path,
        "target_path": str(target),
        "content": content,
        "diff": diff,
        "summary": summary,
        "status": "pending_approval"
    }

    with _LOCK:
        _PENDING[proposal_id] = record

    return {
        "proposal_id": proposal_id,
        "project_name": analysis.project_name,
        "layer": layer,
        "target_path": str(target),
        "summary": summary,
        "content": content,
        "diff": diff,
        "status": record["status"]
    }


def approve_proposal(proposal_id: str):
    """
    Write a proposed file only after explicit approval.
    Existing files are never overwritten.
    """

    with _LOCK:

        record = _PENDING.get(proposal_id)

        if not record:
            raise ValueError(
                "Proposal not found; proposals are cleared when the API restarts"
            )

        if record["status"] != "pending_approval":
            raise ValueError(
                f"Proposal is already {record['status']}"
            )

        # Revalidate the target using a fresh project analysis.
        target = _target(
            record["project_path"],
            record["layer"],
            record["relative_path"]
        )

        if str(target) != record["target_path"]:
            raise ValueError(
                "Target path changed since proposal creation"
            )

        try:
            with target.open(
                "x",
                encoding="utf-8",
                newline="\n"
            ) as f:
                f.write(record["content"])

        except FileExistsError as exc:
            raise ValueError(
                "Target now exists; refusing to overwrite"
            ) from exc

        record["status"] = "approved_and_written"

        return {
            "proposal_id": proposal_id,
            "status": record["status"],
            "target_path": str(target),
            "message": "Approved and created the new file"
        }


def reject_proposal(proposal_id: str):

    with _LOCK:

        record = _PENDING.get(proposal_id)

        if not record:
            raise ValueError(
                "Proposal not found; proposals are cleared when the API restarts"
            )

        if record["status"] != "pending_approval":
            raise ValueError(
                f"Proposal is already {record['status']}"
            )

        record["status"] = "rejected"

        return {
            "proposal_id": proposal_id,
            "status": "rejected",
            "target_path": record["target_path"],
            "message": "Rejected; no file was written"
        }

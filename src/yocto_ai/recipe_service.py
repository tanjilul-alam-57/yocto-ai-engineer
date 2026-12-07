from __future__ import annotations

import re
from pathlib import Path

from yocto_ai.analyzer import analyze_project
from yocto_ai.models import (
    RecipeDetailsResponse,
    RecipeSearchResponse,
    RecipeSearchResult,
)

MAX_RECIPE_FILE_BYTES = 200_000
SKIP_DIRS = {
    ".git", ".repo", "tmp", "sstate-cache", "downloads",
    "node_modules", ".venv", "__pycache__", "build",
}


def _assignment(text: str, key: str) -> str | None:
    # Static, deliberately limited parser. It does not evaluate BitBake syntax.
    pattern = re.compile(
        rf"^\s*{re.escape(key)}(?:\s*:[\w.+-]+)?\s*(?:\?=|:=|\+=|\.=|=)\s*(['\"])(.*?)\1",
        re.MULTILINE | re.DOTALL,
    )
    matches = pattern.findall(text)
    if not matches:
        return None
    value = matches[-1][1].strip()
    return value or None


def _tokens(value: str | None) -> list[str]:
    if not value:
        return []
    return [
        token for token in re.split(r"\s+", value.strip())
        if token and not token.startswith("${")
    ]


def _all_assignments(text: str, key: str) -> list[str]:
    pattern = re.compile(
        rf"^\s*{re.escape(key)}(?:\s*:[\w.+-]+)?\s*(?:\?=|:=|\+=|\.=|=)\s*(['\"])(.*?)\1",
        re.MULTILINE | re.DOTALL,
    )
    return [match[1].strip() for match in pattern.findall(text)]


def _recipe_metadata(path: Path, layer_name: str) -> RecipeSearchResult:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""

    depends = []
    rdepends = []
    inherits = []
    for value in _all_assignments(text, "DEPENDS"):
        depends.extend(_tokens(value))
    for value in _all_assignments(text, "RDEPENDS"):
        rdepends.extend(_tokens(value))

    inherit_match = re.findall(r"^\s*inherit\s+(.+?)\s*$", text, re.MULTILINE)
    for line in inherit_match:
        inherits.extend(_tokens(line.split("#", 1)[0]))

    return RecipeSearchResult(
        name=path.name.rsplit(".", 1)[0],
        layer=layer_name,
        file=str(path),
        kind="recipe" if path.name.endswith(".bb") else "append",
        summary=_assignment(text, "SUMMARY"),
        description=_assignment(text, "DESCRIPTION"),
        license=_assignment(text, "LICENSE"),
        inherits=sorted(set(inherits)),
        depends=sorted(set(depends)),
        rdepends=sorted(set(rdepends)),
    )


def _project_layers(project_path: str):
    analysis = analyze_project(project_path)
    layers = []
    for config in analysis.build_configs:
        for layer in config.layer_details:
            if layer.exists:
                layers.append((analysis, layer.name, Path(layer.resolved_path)))
    return analysis, layers


def search_recipes(
    project_path: str, query: str, layer_filter: str | None = None, limit: int = 30
) -> RecipeSearchResponse:
    analysis, layers = _project_layers(project_path)
    needle = query.casefold()
    results: list[RecipeSearchResult] = []

    for _, layer_name, layer_path in layers:
        if layer_filter and layer_filter.casefold() not in layer_name.casefold():
            continue

        for current, dirs, files in __import__("os").walk(layer_path):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            for filename in files:
                if not (filename.endswith(".bb") or filename.endswith(".bbappend")):
                    continue
                recipe_path = Path(current) / filename
                stem = filename.rsplit(".", 1)[0]
                if needle not in stem.casefold():
                    continue
                results.append(_recipe_metadata(recipe_path, layer_name))
                if len(results) >= limit:
                    break
            if len(results) >= limit:
                break
        if len(results) >= limit:
            break

    results.sort(key=lambda item: (
        item.name.casefold() != needle,
        item.kind != "recipe",
        item.name.casefold(),
    ))
    return RecipeSearchResponse(
        project_name=analysis.project_name,
        query=query,
        result_count=len(results),
        results=results,
    )


def recipe_details(
    project_path: str, recipe_name: str, layer_filter: str | None = None
) -> RecipeDetailsResponse:
    search = search_recipes(project_path, recipe_name, layer_filter, limit=100)
    matches = [
        item for item in search.results
        if item.name.casefold() == recipe_name.casefold()
        and item.kind == "recipe"
    ]
    if not matches:
        raise ValueError(f"Recipe '{recipe_name}' was not found in configured layers")
    if len(matches) > 1 and not layer_filter:
        layer_names = ", ".join(sorted({item.layer for item in matches}))
        raise ValueError(
            f"Recipe '{recipe_name}' exists in multiple layers ({layer_names}); "
            "specify the layer parameter"
        )

    selected = matches[0]
    path = Path(selected.file)
    try:
        size = path.stat().st_size
        with path.open("r", encoding="utf-8", errors="replace") as stream:
            content = stream.read(MAX_RECIPE_FILE_BYTES + 1)
    except OSError as exc:
        raise ValueError(f"Cannot read recipe file: {exc}") from exc

    truncated = size > MAX_RECIPE_FILE_BYTES or len(content) > MAX_RECIPE_FILE_BYTES
    content = content[:MAX_RECIPE_FILE_BYTES]
    return RecipeDetailsResponse(
        project_name=search.project_name,
        recipe=selected,
        content=content,
        content_truncated=truncated,
    )

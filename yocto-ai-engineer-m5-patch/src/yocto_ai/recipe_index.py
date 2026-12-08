from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from yocto_ai.analyzer import analyze_project

MAX_METADATA_BYTES = 200_000
MAX_EXAMPLE_BYTES = 8_000
SKIP_DIRS = {".git", ".repo", ".svn", ".venv", "__pycache__", "node_modules", "tmp", "sstate-cache", "downloads", "build", "cache", "out"}


def _database_path(project_path: str) -> Path:
    root = Path(project_path).expanduser().resolve(strict=True)
    key = hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:24]
    directory = Path.home() / ".local" / "share" / "yocto-ai-engineer" / "indexes"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{key}.sqlite3"


def _connect(db_path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(str(db_path), timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS recipes (
            path TEXT PRIMARY KEY, project_path TEXT NOT NULL, layer TEXT NOT NULL,
            name TEXT NOT NULL, kind TEXT NOT NULL, size_bytes INTEGER NOT NULL,
            mtime_ns INTEGER NOT NULL, summary TEXT, description TEXT, license TEXT,
            inherits_json TEXT NOT NULL, depends_json TEXT NOT NULL, rdepends_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_recipes_name ON recipes(name);
        CREATE INDEX IF NOT EXISTS idx_recipes_layer ON recipes(layer);
        CREATE TABLE IF NOT EXISTS index_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    """)
    return db


def _assignment(text: str, key: str) -> str | None:
    pattern = re.compile(rf"^\s*{re.escape(key)}(?:\s*:[\w.+-]+)?\s*(?:\?=|:=|\+=|\.=|=)\s*(['\"])(.*?)\1", re.MULTILINE | re.DOTALL)
    matches = pattern.findall(text)
    return matches[-1][1].strip() or None if matches else None


def _all_assignments(text: str, key: str) -> list[str]:
    pattern = re.compile(rf"^\s*{re.escape(key)}(?:\s*:[\w.+-]+)?\s*(?:\?=|:=|\+=|\.=|=)\s*(['\"])(.*?)\1", re.MULTILINE | re.DOTALL)
    return [m[1].strip() for m in pattern.findall(text)]


def _tokens(values: list[str]) -> list[str]:
    return sorted({token for value in values for token in re.split(r"\s+", value.strip()) if token and not token.startswith("${")})


def _metadata(path: Path) -> dict[str, Any]:
    try:
        text = path.read_bytes()[:MAX_METADATA_BYTES].decode("utf-8", errors="replace")
    except OSError:
        text = ""
    inherit_lines = re.findall(r"^\s*inherit\s+(.+?)\s*$", text, re.MULTILINE)
    return {
        "summary": _assignment(text, "SUMMARY"),
        "description": _assignment(text, "DESCRIPTION"),
        "license": _assignment(text, "LICENSE"),
        "inherits": _tokens([line.split("#", 1)[0] for line in inherit_lines]),
        "depends": _tokens(_all_assignments(text, "DEPENDS")),
        "rdepends": _tokens(_all_assignments(text, "RDEPENDS")),
    }


def _configured_layers(project_path: str):
    analysis = analyze_project(project_path)
    layers: dict[str, Path] = {}
    for config in analysis.build_configs:
        for layer in config.layer_details:
            if layer.exists:
                layers[layer.name] = Path(layer.resolved_path).resolve(strict=True)
    if not layers:
        raise ValueError("No existing configured Yocto layers were found")
    return analysis, layers


def rebuild_index(project_path: str) -> dict[str, Any]:
    analysis, layers = _configured_layers(project_path)
    root = Path(analysis.project_path).resolve(strict=True)
    db_path = _database_path(str(root))
    db = _connect(db_path)
    discovered: set[str] = set()
    scanned = updated = 0
    try:
        for layer_name, layer_root in layers.items():
            for current, dirs, filenames in os.walk(layer_root):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
                for filename in filenames:
                    if not (filename.endswith(".bb") or filename.endswith(".bbappend")):
                        continue
                    path = (Path(current) / filename).resolve()
                    key = str(path)
                    discovered.add(key)
                    scanned += 1
                    try:
                        stat = path.stat()
                    except OSError:
                        continue
                    old = db.execute("SELECT size_bytes, mtime_ns FROM recipes WHERE path=?", (key,)).fetchone()
                    if old and old["size_bytes"] == stat.st_size and old["mtime_ns"] == stat.st_mtime_ns:
                        continue
                    meta = _metadata(path)
                    kind = "recipe" if filename.endswith(".bb") else "append"
                    db.execute("""INSERT INTO recipes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                        ON CONFLICT(path) DO UPDATE SET project_path=excluded.project_path,
                        layer=excluded.layer,name=excluded.name,kind=excluded.kind,
                        size_bytes=excluded.size_bytes,mtime_ns=excluded.mtime_ns,
                        summary=excluded.summary,description=excluded.description,license=excluded.license,
                        inherits_json=excluded.inherits_json,depends_json=excluded.depends_json,
                        rdepends_json=excluded.rdepends_json""",
                        (key, str(root), layer_name, filename.rsplit(".", 1)[0], kind,
                         stat.st_size, stat.st_mtime_ns, meta["summary"], meta["description"], meta["license"],
                         json.dumps(meta["inherits"]), json.dumps(meta["depends"]), json.dumps(meta["rdepends"])))
                    updated += 1
        old_paths = [r[0] for r in db.execute("SELECT path FROM recipes").fetchall()]
        stale = [p for p in old_paths if p not in discovered]
        if stale:
            db.executemany("DELETE FROM recipes WHERE path=?", [(p,) for p in stale])
        now = datetime.now(timezone.utc).isoformat()
        db.execute("INSERT INTO index_meta VALUES('indexed_at', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (now,))
        db.commit()
        counts = db.execute("SELECT COUNT(*) total, SUM(kind='recipe') recipes, SUM(kind='append') appends FROM recipes").fetchone()
        return {"project_name": analysis.project_name, "project_path": str(root), "indexed": True,
                "scanned_files": scanned, "updated_files": updated, "removed_files": len(stale),
                "total_files": counts["total"] or 0, "recipe_count": counts["recipes"] or 0,
                "append_count": counts["appends"] or 0, "layer_count": len(layers),
                "indexed_at": now, "database": str(db_path),
                "metadata_mode": "static_extraction_not_bitbake_evaluation"}
    finally:
        db.close()


def get_index_status(project_path: str) -> dict[str, Any]:
    root = Path(project_path).expanduser().resolve(strict=True)
    db_path = _database_path(str(root))
    if not db_path.exists():
        return {"project_path": str(root), "indexed": False, "total_files": 0,
                "recipe_count": 0, "append_count": 0, "indexed_at": None, "database": str(db_path)}
    db = _connect(db_path)
    try:
        counts = db.execute("SELECT COUNT(*) total, SUM(kind='recipe') recipes, SUM(kind='append') appends FROM recipes").fetchone()
        stamp = db.execute("SELECT value FROM index_meta WHERE key='indexed_at'").fetchone()
        return {"project_path": str(root), "indexed": True, "total_files": counts["total"] or 0,
                "recipe_count": counts["recipes"] or 0, "append_count": counts["appends"] or 0,
                "indexed_at": stamp["value"] if stamp else None, "database": str(db_path)}
    finally:
        db.close()


def search_index(project_path: str, query: str, layer: str | None = None, limit: int = 30) -> dict[str, Any]:
    root = Path(project_path).expanduser().resolve(strict=True)
    db_path = _database_path(str(root))
    if not db_path.exists():
        raise ValueError("Recipe index not found. Run POST /api/v1/index/rebuild first.")
    db = _connect(db_path)
    try:
        like = f"%{query.strip()}%"
        sql = "SELECT * FROM recipes WHERE (name LIKE ? COLLATE NOCASE OR summary LIKE ? COLLATE NOCASE OR description LIKE ? COLLATE NOCASE OR path LIKE ? COLLATE NOCASE)"
        params: list[Any] = [like, like, like, like]
        if layer:
            sql += " AND layer LIKE ? COLLATE NOCASE"
            params.append(f"%{layer}%")
        sql += " ORDER BY CASE WHEN name=? COLLATE NOCASE THEN 0 ELSE 1 END, CASE WHEN kind='recipe' THEN 0 ELSE 1 END, name COLLATE NOCASE LIMIT ?"
        params.extend([query.strip(), max(1, min(int(limit), 100))])
        rows = db.execute(sql, params).fetchall()
        results = [{"name": r["name"], "layer": r["layer"], "file": r["path"], "kind": r["kind"],
                    "summary": r["summary"], "description": r["description"], "license": r["license"],
                    "inherits": json.loads(r["inherits_json"]), "depends": json.loads(r["depends_json"]),
                    "rdepends": json.loads(r["rdepends_json"])} for r in rows]
        return {"project_path": str(root), "query": query, "result_count": len(results), "results": results}
    finally:
        db.close()


def build_recipe_generation_context(project_path: str, layer: str, instruction: str, limit: int = 3) -> str:
    root = Path(project_path).expanduser().resolve(strict=True)
    db_path = _database_path(str(root))
    if not db_path.exists():
        return "No recipe index is available. Do not claim existing recipes were inspected; ask the user to build the index."
    results = search_index(str(root), instruction[:120], layer=layer, limit=limit)["results"]
    db = _connect(db_path)
    try:
        if not results:
            rows = db.execute("SELECT * FROM recipes WHERE layer LIKE ? AND kind='recipe' ORDER BY name COLLATE NOCASE LIMIT ?", (f"%{layer}%", limit)).fetchall()
            results = [{"name": r["name"], "layer": r["layer"], "file": r["path"], "summary": r["summary"],
                        "license": r["license"], "inherits": json.loads(r["inherits_json"]),
                        "depends": json.loads(r["depends_json"])} for r in rows]
    finally:
        db.close()
    blocks = ["These are actual indexed project recipes. Treat them as examples, not proof that their dependencies belong in a new recipe. Metadata is statically extracted; BitBake has not evaluated it."]
    for item in results[:limit]:
        try:
            content = Path(item["file"]).read_text(encoding="utf-8", errors="replace")[:MAX_EXAMPLE_BYTES]
        except OSError:
            continue
        blocks.append(f"\n--- {item['name']} ({item['layer']}) ---\nFile: {item['file']}\nSUMMARY: {item.get('summary')}\nLICENSE: {item.get('license')}\nINHERITS: {', '.join(item.get('inherits') or [])}\nDEPENDS: {', '.join(item.get('depends') or [])}\nCONTENT:\n{content}")
    return "\n".join(blocks) if len(blocks) > 1 else f"No recipe examples found in layer {layer!r}."

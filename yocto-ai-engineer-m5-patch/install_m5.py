from pathlib import Path
import shutil
import sys

PATCH = Path(__file__).resolve().parent
PROJECT = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else Path.home() / "yocto-ai-engineer"
PKG = PROJECT / "src" / "yocto_ai"
API, CHANGE = PKG / "api.py", PKG / "change_service.py"
if not (PROJECT / ".venv").exists() or not API.exists() or not CHANGE.exists():
    raise SystemExit(f"M4 project files or .venv not found under {PROJECT}")
a = API.read_text(encoding="utf-8")
c = CHANGE.read_text(encoding="utf-8")
anchors = [
    (a.count('from fastapi import FastAPI, HTTPException') == 1, "api import"),
    (a.count('def health():\n    return {"status": "ok", "service": "yocto-ai-engineer"}') == 1, "health route"),
    (c.count('from yocto_ai.ollama_client import ask_model') == 1, "change service import"),
    (c.count('    content = ask_model(system, prompt).strip()') == 1, "model call"),
]
failed = [name for ok, name in anchors if not ok]
if failed:
    raise SystemExit("Source does not match expected M4 version; no changes made: " + ", ".join(failed))
for path in (API, CHANGE):
    backup = path.with_suffix(path.suffix + ".m5.bak")
    if not backup.exists():
        shutil.copy2(path, backup)
shutil.copy2(PATCH / "src" / "yocto_ai" / "recipe_index.py", PKG / "recipe_index.py")
a = a.replace('from fastapi import FastAPI, HTTPException', 'from fastapi import FastAPI, HTTPException\nfrom pydantic import BaseModel, Field\nfrom yocto_ai.recipe_index import rebuild_index, get_index_status, search_index', 1)
health = 'def health():\n    return {"status": "ok", "service": "yocto-ai-engineer"}'
extra = '''def health():
    return {"status": "ok", "service": "yocto-ai-engineer"}

class IndexProjectRequest(BaseModel):
    project_path: str = Field(min_length=1)

class IndexSearchRequest(BaseModel):
    project_path: str = Field(min_length=1)
    query: str = Field(min_length=1)
    layer: str | None = None
    limit: int = Field(default=30, ge=1, le=100)

@app.post("/api/v1/index/rebuild")
def index_rebuild(request: IndexProjectRequest):
    try:
        return rebuild_index(request.project_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

@app.get("/api/v1/index/status")
def index_status_route(project_path: str):
    try:
        return get_index_status(project_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

@app.post("/api/v1/index/search")
def index_search(request: IndexSearchRequest):
    try:
        return search_index(request.project_path, request.query, request.layer, request.limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))'''
a = a.replace(health, extra, 1)
c = c.replace('from yocto_ai.ollama_client import ask_model', 'from yocto_ai.ollama_client import ask_model\nfrom yocto_ai.recipe_index import build_recipe_generation_context', 1)
c = c.replace('    content = ask_model(system, prompt).strip()', '    recipe_context = build_recipe_generation_context(project_path, layer, instruction, limit=3)\n    prompt += "\\n\\nEXISTING PROJECT RECIPE CONTEXT:\\n" + recipe_context\n    content = ask_model(system, prompt).strip()', 1)
API.write_text(a, encoding="utf-8")
CHANGE.write_text(c, encoding="utf-8")
print("M5.1 installed. Backups: api.py.m5.bak and change_service.py.m5.bak")
print(f"Project: {PROJECT}")

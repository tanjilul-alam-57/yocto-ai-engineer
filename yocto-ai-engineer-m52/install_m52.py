#!/usr/bin/env python3
from pathlib import Path
import shutil
import sys

def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python install_m52.py /path/to/yocto-ai-engineer")
    root = Path(sys.argv[1]).expanduser().resolve()
    package = root / "src" / "yocto_ai"
    api = package / "api.py"
    source = Path(__file__).parent / "src" / "yocto_ai" / "recipe_validator.py"
    if not api.is_file() or not source.is_file():
        raise SystemExit("Could not find api.py or recipe_validator.py. No changes made.")
    text = api.read_text(encoding="utf-8")
    marker = '@app.post("/api/v1/recipes/validate")'
    if marker in text:
        raise SystemExit("M5.2 route already exists. No changes made.")
    app_pos = text.find("app = FastAPI(")
    if app_pos < 0:
        app_pos = text.find("app=FastAPI(")
    if app_pos < 0:
        raise SystemExit("Could not find FastAPI app declaration. No changes made.")
    backup = api.with_name("api.py.m52.bak")
    if backup.exists():
        raise SystemExit(f"{backup} already exists. No changes made.")
    shutil.copy2(api, backup)
    shutil.copy2(source, package / "recipe_validator.py")
    import_line = "from yocto_ai.recipe_validator import validate_recipe_content"
    if import_line not in text:
        text = text[:app_pos] + import_line + "\n\n" + text[app_pos:]
    route = (
        '\n\n@app.post("/api/v1/recipes/validate")\n'
        'async def validate_recipe_endpoint(payload: dict):\n'
        '    content = payload.get("content", "")\n'
        '    filename = payload.get("filename", "generated.bb")\n'
        '    recipe_dir = payload.get("recipe_dir")\n'
        '    layer_root = payload.get("layer_root")\n'
        '    if recipe_dir and layer_root:\n'
        '        from pathlib import Path\n'
        '        try:\n'
        '            root_path = Path(layer_root).expanduser().resolve()\n'
        '            candidate = Path(recipe_dir).expanduser().resolve()\n'
        '            if candidate != root_path and root_path not in candidate.parents:\n'
        '                return {"valid": False, "error_count": 1, "warning_count": 0, "info_count": 0, '
        '"issues": [{"severity": "error", "code": "PATH_OUTSIDE_LAYER", '
        '"message": "recipe_dir must be inside layer_root.", "line": None, '
        '"suggestion": "Choose a directory inside the selected layer."}], '
        '"validation_mode": "static_only_not_bitbake_parse"}\n'
        '        except (OSError, RuntimeError, ValueError):\n'
        '            return {"valid": False, "error_count": 1, "warning_count": 0, "info_count": 0, '
        '"issues": [{"severity": "error", "code": "INVALID_PATH", '
        '"message": "The supplied recipe or layer path is invalid.", "line": None, '
        '"suggestion": "Check the selected layer and recipe directory."}], '
        '"validation_mode": "static_only_not_bitbake_parse"}\n'
        '    return validate_recipe_content(content, filename, recipe_dir, layer_root)\n'
    )
    api.write_text(text + route, encoding="utf-8")
    print("M5.2 installed successfully.")
    print("Backup:", backup)
    print("New module:", package / "recipe_validator.py")
    print("Endpoint: POST /api/v1/recipes/validate")
    print("Restart the FastAPI backend before testing.")

if __name__ == "__main__":
    main()

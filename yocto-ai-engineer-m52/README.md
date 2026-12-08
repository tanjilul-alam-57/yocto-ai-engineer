# Yocto AI Engineer — M5.2

Extract the ZIP, then run in Ubuntu/WSL:

```bash
cd ~/yocto-ai-engineer
source .venv/bin/activate
python /path/to/extracted/install_m52.py ~/yocto-ai-engineer
```

The installer backs up `src/yocto_ai/api.py` to `api.py.m52.bak`,
adds `recipe_validator.py`, and registers `POST /api/v1/recipes/validate`.
It does not write recipe files or execute BitBake.

Restart the FastAPI backend after installation.

Test:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/recipes/validate \
  -H 'Content-Type: application/json' \
  -d '{"filename":"hello-world.bb","content":"SUMMARY = \"Hello World\"\nLICENSE = \"MIT\"\nP = \"${B}\"\nINCULDEPV = \"1\"\n"}'
```

Expected findings: warning for `P`, error for `INCULDEPV`.

Optional fields: `recipe_dir` and `layer_root` enable basic local SRC_URI
file checks and .bbappend target checks. `recipe_dir` must be inside
`layer_root`.

Static checks only; this is not a substitute for BitBake parsing or building.

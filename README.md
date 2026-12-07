# Yocto AI Engineer — M1

Read-only Yocto project discovery with FastAPI and a PySide6 + Qt Quick/QML desktop shell.

## Setup (Ubuntu 24.04 / WSL)

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip git
cd yocto-ai-engineer
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,desktop]"
```

Run the API:
```bash
uvicorn yocto_ai.api:app --reload --host 127.0.0.1 --port 8000
```

In another terminal:
```bash
source .venv/bin/activate
python -m yocto_ai.desktop.main
```

Run tests:
```bash
pytest
```

API docs: http://127.0.0.1:8000/docs

M1 never sources Yocto configuration, executes BitBake, or modifies project files.
# yocto-ai-engineer

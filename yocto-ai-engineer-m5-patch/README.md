# Yocto AI Engineer — M5.1 Recipe Index

Adds a persistent SQLite index for `.bb` and `.bbappend` files in configured Yocto layers, exposes index API routes, and supplies up to three real recipe examples to M4 proposal generation.

## Install

Extract the ZIP, then from the extracted directory run:

```bash
source ~/yocto-ai-engineer/.venv/bin/activate
python install_m5.py ~/yocto-ai-engineer
```

The installer checks expected M4 source anchors before changing anything and creates `api.py.m5.bak` and `change_service.py.m5.bak`.

## Restart backend

Stop the old Uvicorn process with Ctrl+C, then:

```bash
cd ~/yocto-ai-engineer
source .venv/bin/activate
export YOCTO_MOUNT_ROOTS=/mnt/yocto-ubuntu
uvicorn yocto_ai.api:app --host 127.0.0.1 --port 8000 --reload
```

## Build or refresh the index

```bash
curl -X POST http://127.0.0.1:8000/api/v1/index/rebuild \
  -H 'Content-Type: application/json' \
  -d '{"project_path":"/mnt/yocto-ubuntu/home/alam/yocto-lab/poky"}'
```

The initial scan walks the configured layers. Later refreshes re-parse only files whose size or modification time changed, and remove deleted files from the index.

## Check status

```bash
curl --get http://127.0.0.1:8000/api/v1/index/status \
  --data-urlencode 'project_path=/mnt/yocto-ubuntu/home/alam/yocto-lab/poky'
```

## Search

```bash
curl -X POST http://127.0.0.1:8000/api/v1/index/search \
  -H 'Content-Type: application/json' \
  -d '{"project_path":"/mnt/yocto-ubuntu/home/alam/yocto-lab/poky","query":"system-monitor","limit":10}'
```

## Scope and limitations

- Extracts static SUMMARY, DESCRIPTION, LICENSE, inherit, DEPENDS and RDEPENDS text.
- Does not evaluate BitBake variable expansion, Python expressions, overrides, providers, tasks or builds.
- Stores SQLite outside the Yocto source tree under `~/.local/share/yocto-ai-engineer/indexes/`.
- Adds API endpoints; GUI index controls are a later M5 increment.
- Generation uses indexed files as examples, not as authoritative dependency instructions.

## Rollback

Stop Uvicorn, then:

```bash
cd ~/yocto-ai-engineer/src/yocto_ai
cp api.py.m5.bak api.py
cp change_service.py.m5.bak change_service.py
rm -f recipe_index.py
```

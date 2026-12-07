# M1 architecture

```text
Qt6 desktop (PySide6)
       | HTTP on 127.0.0.1
       v
FastAPI backend
       |
       v
Read-only project analyzer
       +-- discover conf/bblayers.conf
       +-- inspect local.conf
       +-- collect Git metadata
       +-- return structured JSON
```

The analyzer never sources BitBake configuration or executes project scripts.
Build execution is out of scope for M1.

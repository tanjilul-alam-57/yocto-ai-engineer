
from fastapi import FastAPI, HTTPException

from yocto_ai.analyzer import analyze_project
from yocto_ai.models import (
    AnalyzeProjectRequest,
    ProjectAnalysis,
    ChatRequest,
    ChatResponse
)
from yocto_ai.context_builder import build_context
from yocto_ai.ollama_client import ask_model, OLLAMA_MODEL

app = FastAPI(title="Yocto AI Engineer API")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/v1/projects/analyze")
def analyze(request: AnalyzeProjectRequest):
    try:
        return analyze_project(request.project_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/v1/chat", response_model=ChatResponse)
def chat(request: ChatRequest):

    try:
        analysis = analyze_project(request.project_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    context = build_context(analysis)

    system_prompt = """
You are Yocto AI Engineer.

You are an expert in:
- Yocto Project
- OpenEmbedded
- BitBake
- Embedded Linux
- Linux kernel
- Device drivers
- CMake
- Cross compilation

Answer using the supplied project information.

Distinguish between:
1. Facts discovered in the project
2. General Yocto knowledge
3. Your recommendations

Never invent project configuration or build results.
If information is missing, explain what needs to be inspected.
Do not claim to have executed commands or modified files.
"""

    user_prompt = f"""
PROJECT CONTEXT:

{context}

USER QUESTION:

{request.question}
"""

    try:
        answer = ask_model(system_prompt, user_prompt)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    return ChatResponse(
        project_name=analysis.project_name,
        answer=answer,
        model=OLLAMA_MODEL
    )

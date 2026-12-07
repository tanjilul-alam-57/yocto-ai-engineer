from fastapi import FastAPI, HTTPException

from yocto_ai.analyzer import analyze_project
from yocto_ai.context_builder import build_context
from yocto_ai.models import (
    AnalyzeProjectRequest,
    ChatRequest,
    ChatResponse,
    ProjectAnalysis,
    RecipeDetailsRequest,
    RecipeDetailsResponse,
    RecipeSearchRequest,
    RecipeSearchResponse,
)
from yocto_ai.ollama_client import ask_model, OLLAMA_MODEL
from yocto_ai.recipe_service import recipe_details, search_recipes

app = FastAPI(title="Yocto AI Engineer API")


@app.get("/health")
def health():
    return {"status": "ok", "service": "yocto-ai-engineer"}


@app.post("/api/v1/projects/analyze", response_model=ProjectAnalysis)
def analyze(request: AnalyzeProjectRequest):
    try:
        return analyze_project(request.project_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/v1/recipes/search", response_model=RecipeSearchResponse)
def recipes_search(request: RecipeSearchRequest):
    try:
        return search_recipes(
            request.project_path,
            request.query,
            request.layer,
            request.limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/v1/recipes/details", response_model=RecipeDetailsResponse)
def recipes_details(request: RecipeDetailsRequest):
    try:
        return recipe_details(
            request.project_path,
            request.recipe_name,
            request.layer,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/v1/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    try:
        analysis = analyze_project(request.project_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    context = build_context(analysis)
    system_prompt = """
You are Yocto AI Engineer, an expert in Yocto Project, OpenEmbedded,
BitBake, Embedded Linux, Linux kernel, device drivers and CMake.

Answer using supplied project information. Distinguish discovered facts,
general Yocto knowledge and recommendations. Never invent project files,
configuration, dependencies or build results. The analyzer is static and
does not evaluate BitBake metadata or run builds. Do not claim to execute
commands or modify files.
"""
    user_prompt = f"PROJECT CONTEXT:\n{context}\n\nUSER QUESTION:\n{request.question}"

    try:
        answer = ask_model(system_prompt, user_prompt)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    return ChatResponse(
        project_name=analysis.project_name,
        answer=answer,
        model=OLLAMA_MODEL,
    )

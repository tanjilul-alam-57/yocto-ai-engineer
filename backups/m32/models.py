from pydantic import BaseModel, Field


class AnalyzeProjectRequest(BaseModel):
    project_path: str = Field(min_length=1)


class GitInfo(BaseModel):
    is_git_repository: bool
    branch: str | None = None
    commit: str | None = None
    remote_names: list[str] = Field(default_factory=list)


class RecipeInfo(BaseModel):
    name: str
    file: str
    depends: list[str] = Field(default_factory=list)
    rdepends: list[str] = Field(default_factory=list)


class LayerInfo(BaseModel):
    name: str
    configured_path: str
    resolved_path: str
    exists: bool
    collection: str | None = None
    priority: int | None = None
    layer_dependencies: list[str] = Field(default_factory=list)
    series_compat: list[str] = Field(default_factory=list)
    recipe_count: int = 0
    append_count: int = 0
    recipe_samples: list[str] = Field(default_factory=list)


class BuildConfigInfo(BaseModel):
    build_dir: str
    bblayers_conf: str
    local_conf: str | None = None
    machine: str | None = None
    distro: str | None = None
    image_install: list[str] = Field(default_factory=list)
    # Keep this field as strings for compatibility with the existing API/UI.
    layers: list[str] = Field(default_factory=list)
    layer_details: list[LayerInfo] = Field(default_factory=list)
    recipe_count: int = 0
    append_count: int = 0
    recipe_samples: list[RecipeInfo] = Field(default_factory=list)


class ProjectAnalysis(BaseModel):
    project_path: str
    project_name: str
    detected_kind: str
    git: GitInfo
    build_configs: list[BuildConfigInfo]
    warnings: list[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    project_path: str = Field(min_length=1)
    question: str = Field(min_length=1)


class ChatResponse(BaseModel):
    project_name: str
    answer: str
    model: str

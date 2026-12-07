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
class RecipeSearchRequest(BaseModel):
    project_path: str = Field(min_length=1)
    query: str = Field(min_length=1)
    layer: str | None = None
    limit: int = Field(default=30, ge=1, le=100)
class RecipeSearchResult(BaseModel):
    name: str
    layer: str
    file: str
    kind: str
    summary: str | None = None
    description: str | None = None
    license: str | None = None
    inherits: list[str] = Field(default_factory=list)
    depends: list[str] = Field(default_factory=list)
    rdepends: list[str] = Field(default_factory=list)
class RecipeSearchResponse(BaseModel):
    project_name: str
    query: str
    result_count: int
    results: list[RecipeSearchResult] = Field(default_factory=list)
class RecipeDetailsRequest(BaseModel):
    project_path: str = Field(min_length=1)
    recipe_name: str = Field(min_length=1)
    layer: str | None = None
class RecipeDetailsResponse(BaseModel):
    project_name: str
    recipe: RecipeSearchResult
    content: str
    content_truncated: bool = False
class WorkspaceInspectRequest(BaseModel):
    project_path: str = Field(min_length=1)
    file_path: str = Field(min_length=1)
class WorkspaceInspectResponse(BaseModel):
    file_path: str
    size_bytes: int
    content: str
    truncated: bool = False
class ChangeProposalRequest(BaseModel):
    project_path: str = Field(min_length=1)
    layer: str = Field(min_length=1)
    relative_path: str = Field(min_length=1)
    instruction: str = Field(min_length=1, max_length=4000)
class ChangeProposalResponse(BaseModel):
    proposal_id: str
    project_name: str
    layer: str
    target_path: str
    summary: str
    content: str
    diff: str
    status: str = "pending_approval"
class ChangeDecisionRequest(BaseModel):
    proposal_id: str = Field(min_length=1)
class ChangeDecisionResponse(BaseModel):
    proposal_id: str
    status: str
    target_path: str
    message: str

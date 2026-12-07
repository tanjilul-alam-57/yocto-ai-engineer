from pydantic import BaseModel, Field


class AnalyzeProjectRequest(BaseModel):
    project_path: str = Field(min_length=1)


class GitInfo(BaseModel):
    is_git_repository: bool
    branch: str | None = None
    commit: str | None = None
    remote_names: list[str] = Field(default_factory=list)


class BuildConfigInfo(BaseModel):
    build_dir: str
    bblayers_conf: str
    local_conf: str | None = None
    machine: str | None = None
    distro: str | None = None
    image_install: list[str] = Field(default_factory=list)
    layers: list[str] = Field(default_factory=list)


class ProjectAnalysis(BaseModel):
    project_path: str
    project_name: str
    detected_kind: str
    git: GitInfo
    build_configs: list[BuildConfigInfo]
    warnings: list[str] = Field(default_factory=list)

class ChatRequest(BaseModel):
    project_path: str
    question: str


class ChatResponse(BaseModel):
    project_name: str
    answer: str
    model: str
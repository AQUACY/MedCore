from pydantic import BaseModel, Field


class CitationOut(BaseModel):
    document_id: str
    title: str
    version: str | None = None
    status: str | None = None
    effective_date: str | None = None
    department: str | None = None
    file: str | None = None
    paragraph: str | None = None
    page: int | None = None
    section: str | None = None
    source: dict | None = None


class AskOut(BaseModel):
    answer: str
    grounding: str
    refused: bool = False
    refusal_reason: str | None = None
    citations: list[CitationOut] = Field(default_factory=list)
    event_id: int | None = None
    event_title: str | None = None
    export_id: str | None = None
    template_used: bool = False
    llm_used: bool = False


class AskStatusOut(BaseModel):
    llm: bool
    model: str
    semantic: bool = False
    embed_model: str = "nomic-embed-text"
    online: bool = False
    base_url: str | None = None
    models: list[str] = Field(default_factory=list)
    loaded: list[str] = Field(default_factory=list)
    warm: bool = False


class BrainUpdate(BaseModel):
    base_url: str | None = None
    model: str | None = None

from pydantic import BaseModel, Field


class SearchFilters(BaseModel):
    department: str | None = None
    department_id: int | None = None
    type: str | None = None
    status: str | None = "effective"


class SearchIn(BaseModel):
    q: str = ""
    filters: SearchFilters = Field(default_factory=SearchFilters)
    include_historical: bool = False
    page: int = 1
    page_size: int = 20


class SourceOut(BaseModel):
    section: str | None = None
    page: int | None = None
    file: str | None = None
    paragraph: str | None = None


class SearchHitOut(BaseModel):
    document_id: str
    title: str
    version: str | None = None
    status: str
    effective_date: str | None = None
    department: str
    document_type: str = ""
    classification: str = ""
    owner_name: str | None = None
    next_review_date: str | None = None
    relevance: float = 0
    source: SourceOut | None = None
    snippet: str | None = None


class FacetValue(BaseModel):
    value: str
    count: int


class SearchOut(BaseModel):
    items: list[SearchHitOut]
    total: int
    page: int
    page_size: int
    facets: dict[str, list[FacetValue]]
    semantic_available: bool = False


class ProcessingOut(BaseModel):
    status: str
    error: str | None = None
    retryable: bool = False
    has_file: bool = False
    original_filename: str | None = None
    mime_type: str | None = None
    duplicate: bool = False
    used_by: list[str] = Field(default_factory=list)


class RetryIn(BaseModel):
    from_step: str | None = "extract"

from app.core.deps import AccessContext
from app.modules.governance.models.document import Document, DocumentAccessGrant, DocumentVersion
from app.modules.governance.models.taxonomy import Classification

AUTHORITATIVE_STATES = {"effective", "under_review"}
HISTORICAL_STATES = {"superseded", "archived"}
UNPUBLISHED_STATES = {"draft", "in_review", "revision_required", "approved", "published"}


def _denied_ids(grants: list[DocumentAccessGrant], ctx: AccessContext) -> set[int]:
    denied: set[int] = set()
    for g in grants:
        if g.effect != "deny":
            continue
        if g.user_id == ctx.user_id or (g.department_id and g.department_id == ctx.department_id):
            denied.add(g.document_id)
        if g.role_code and g.role_code in ctx.role_codes:
            denied.add(g.document_id)
    return denied


def document_visible(
    ctx: AccessContext,
    document: Document,
    version: DocumentVersion | None,
    classification: Classification | None,
    deny_ids: set[int] | None = None,
) -> bool:
    if document.is_deleted:
        return False
    if deny_ids and document.id in deny_ids:
        return False
    if ctx.facility_id and document.facility_id != ctx.facility_id and not ctx.is_admin:
        return False
    level = classification.level if classification else document.sensitivity_level
    same_dept = bool(ctx.department_id and document.department_id == ctx.department_id)
    owns = document.id in ctx.owned_document_ids or document.owner_user_id == ctx.user_id or document.author_user_id == ctx.user_id
    dept_officer = same_dept and ctx.has("document.approve", "document.review")
    scope = getattr(document, "visibility_scope", None) or "hospital"
    if scope == "department" and not ctx.is_admin and not same_dept and not owns:
        return False
    if level >= 4 and not ctx.is_admin and not ctx.has("document.confidential.view") and not dept_officer:
        return False
    if level == 3 and not ctx.is_admin and not ctx.has("document.restricted.view") and not same_dept and not owns:
        return False
    if version is None:
        return ctx.is_admin or owns
    if version.lifecycle_state in AUTHORITATIVE_STATES:
        return True
    if version.lifecycle_state in HISTORICAL_STATES:
        return ctx.has("document.view_draft") or ctx.is_admin
    if version.lifecycle_state in UNPUBLISHED_STATES:
        if not ctx.has("document.view_draft"):
            return False
        return (
            ctx.is_admin
            or document.id in ctx.owned_document_ids
            or document.department_id in ctx.department_scope
        )
    return False

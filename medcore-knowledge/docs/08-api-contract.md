# H — API Contract

## H.1 Conventions

Match Ticketing so the future `knowledge_session.py` / `knowledge_client.py` are near-copies
(register C8, architecture A.6).

| Rule | Value |
|---|---|
| Prefix | `/api/v1` |
| Auth | `Authorization: Bearer <jwt>` |
| Health | `GET /health` unauthenticated, `{status, app, env}` |
| Pagination | `page` (1-based) + `page_size` (default 20, max 100). Response: `{items, total, page, page_size}` |
| Errors | FastAPI/HTTPException `{detail: str}` for humans; connector maps that to `{ok: false, error}` |
| Existence leak | Unpermitted document ids return **404**, never 403 (document C) |
| Writes | JSON bodies, Pydantic schemas, no raw ORM dump |
| Versioning | URL prefix is the API version. Breaking changes increment it. |

Rate limiting (slowapi or equivalent) on login, upload, search and ask. Connector traffic uses
the same limits per user, not a privileged bypass.

## H.2 Auth (Ticketing-shaped)

| Method | Path | Notes |
|---|---|---|
| POST | `/api/v1/auth/login/json` | `{username, password}` → `{access_token, refresh_token, token_type: "bearer"}` |
| POST | `/api/v1/auth/login` | OAuth2 form, same tokens |
| POST | `/api/v1/auth/refresh` | |
| GET | `/api/v1/auth/me` | id, username, full_name, email, roles, permissions, department, facility |
| POST | `/api/v1/auth/logout` | Audit only; JWT is stateless. Gateway already drops its copy on sign-out. |

Seed the same usernames as the rest of MedCore (`admin`, `tech1`, `staff1`, …) with Knowledge
roles mapped onto them. A MedCore AI user with no Knowledge row simply reports `not connected`.

## H.3 Documents and versions

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/documents` | Faceted browse. Query: `q`, `department_id`, `type`, `status`, `topic`, `owner_id`, `effective_from`, `effective_to`, `classification`. Default `status=effective`. |
| POST | `/api/v1/documents` | Create controlled object + first draft version. Body: title, type, department, owner, review period, classification, keywords. No file required yet. |
| GET | `/api/v1/documents/{ref}` | Current effective version + metadata + related. `{ref}` is `PHARM-SOP-001`, not the integer id. |
| PATCH | `/api/v1/documents/{ref}` | Metadata the actor may edit. Audited. Cannot change `current_version_id` here. |
| GET | `/api/v1/documents/{ref}/versions` | Version list with states, dates, change descriptions. |
| POST | `/api/v1/documents/{ref}/versions` | Open a new draft version (minor/major). |
| GET | `/api/v1/documents/{ref}/versions/{label}` | One version, including approval timeline. |
| GET | `/api/v1/documents/{ref}/versions/{label}/compare/{other}` | Hunk list (document D.9). |
| GET | `/api/v1/documents/{ref}/related` | Relationship graph neighbours, permission-filtered. |
| POST | `/api/v1/documents/{ref}/related` | Add a relationship (`document.relate`). Inverse materialised. |
| GET | `/api/v1/documents/{ref}/file` | Authorised download of the current effective original. Audited. |
| GET | `/api/v1/documents/{ref}/versions/{label}/file` | Same for a specific version. |

Integer primary keys are never used in public paths. Internal FKs stay internal.

## H.4 Files and ingestion

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/documents/{ref}/versions/{label}/file` | Multipart upload onto a draft / revision_required version. Duplicate SHA-256 returns `409` with the existing file's documents. |
| PUT | `/api/v1/documents/{ref}/versions/{label}/markdown` | Set markdown body. |
| GET | `/api/v1/documents/{ref}/versions/{label}/processing` | Job projection: status, step, error, retryable. |
| POST | `/api/v1/documents/{ref}/versions/{label}/processing/retry` | `processing.manage`. Optional `from_step`. |

## H.5 Workflow

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/documents/{ref}/versions/{label}/submit` | Draft → in_review. Change description required. |
| POST | `/api/v1/documents/{ref}/versions/{label}/withdraw` | Back to draft, or archive if never published. |
| GET | `/api/v1/workflow/inbox` | Stage instances awaiting the current user. |
| POST | `/api/v1/workflow/stages/{id}/approve` | Evidence row. Comment optional. |
| POST | `/api/v1/workflow/stages/{id}/reject` | Comment required. |
| POST | `/api/v1/workflow/stages/{id}/request-revision` | Comment required. |
| POST | `/api/v1/workflow/stages/{id}/delegate` | Enterprise, but the path exists. |
| POST | `/api/v1/documents/{ref}/versions/{label}/publish` | Approved → published → (maybe) effective. `effective_date` in body. |

## H.6 Search and ask

These are the same engine. `ask` is search + grounding + generation.

```http
POST /api/v1/search
{
  "q": "medication error",
  "filters": { "department": "Pharmacy", "type": "sop", "status": "effective" },
  "include_historical": false,
  "page": 1,
  "page_size": 20
}
```

```json
{
  "items": [ { "document_id": "PHARM-SOP-001", "title": "…", "version": "3.0",
               "status": "effective", "effective_date": "2026-07-01",
               "department": "Pharmacy", "relevance": 0.94,
               "source": { "section": "5.2", "page": 8 },
               "snippet": "…" } ],
  "total": 6,
  "page": 1,
  "page_size": 20,
  "facets": { "department": [{"value": "Pharmacy", "count": 4}], "type": [] },
  "semantic_available": true
}
```

```http
POST /api/v1/ask
{ "q": "What is the hospital procedure for reporting a medication error?" }
```

```json
{
  "answer": "According to the Medication Error Management SOP v3.0, staff should follow…",
  "grounding": "high",
  "refused": false,
  "citations": [
    {
      "document_id": "PHARM-SOP-001",
      "title": "Medication Error Management SOP",
      "version": "3.0",
      "status": "effective",
      "effective_date": "2026-07-01",
      "department": "Pharmacy",
      "source": { "section": "5.2", "page": 8 }
    }
  ],
  "refusal_reason": null
}
```

On refusal: `refused: true`, `answer` is the honest sentence, `citations` may still list the
closest visible documents so the user can read them, `refusal_reason` is a machine code
(`insufficient_evidence` / `no_visible_results` / `llm_unavailable`).

## H.7 Compliance, audit, admin

| Area | Paths |
|---|---|
| Acknowledgements | `POST /documents/{ref}/acknowledge` (current effective version); `GET /me/acknowledgements`; `GET /compliance/acknowledgements` (`acknowledgement.view_all`) |
| Reviews | `GET /reviews/dashboard` (due 90/30/now/overdue); `POST /documents/{ref}/reviews/{id}/complete` |
| Dashboards | `GET /dashboards/staff`, `/dashboards/owner`, `/dashboards/management` |
| Analytics | `GET /analytics/searches`, `/analytics/gaps` |
| Audit | `GET /audit?document_ref=&action=&from=&to=` (`audit.view`) |
| Taxonomy | CRUD under `/admin/document-types`, `/admin/classifications`, `/admin/topics`, `/admin/relationship-types`, `/admin/workflows` |
| Users | Ticketing-like `/users` for `system_admin` |

## H.8 Connector surface (built after standalone works)

Read-oriented. Each capability is a thin, structured wrapper over the routes above so the
gateway's `_TOOLS` map stays small and the model sees trimmed JSON (Ticketing already learnt
that large payloads stall generation).

| Tool | Maps to | Returns |
|---|---|---|
| `search_knowledge` | `POST /search` | Ranked evidence list |
| `search_documents` | alias of the above, kept because the spec names both | |
| `search_sop` | `POST /search` with `type=sop` | |
| `get_document` | `GET /documents/{ref}` | Current effective metadata + snippet |
| `get_document_section` | search filtered to one ref + section | Evidence with section/page |
| `get_document_version` | `GET /documents/{ref}/versions/{label}` | |
| `get_document_metadata` | `GET /documents/{ref}` without body | |
| `get_current_policy` | search with `type=policy`, `status=effective`, identifier-or-topic | |
| `find_related_documents` | `GET /documents/{ref}/related` | |
| `ask_knowledge` | `POST /ask` | Grounded answer + citations |

Enterprise extras, same permission model:

| Tool | Maps to |
|---|---|
| `get_documents_due_for_review` | `/reviews/dashboard` |
| `get_pending_acknowledgements` | `/me/acknowledgements?status=pending` |
| `get_document_compliance` | `/compliance/acknowledgements` |

Gateway envelope, identical to Ticketing:

```json
{ "ok": true, "result": { } }
{ "ok": false, "error": "Your Knowledge account is not connected in this session. …" }
```

`NOT_CONNECTED` is returned when the gateway has no Knowledge token for the user — never as a
stand-in for "this document is restricted". Restricted documents look like any other miss.

## H.9 What the connector must never expose

No tools for: approve, reject, publish, archive, delete, change `current_version_id`, change
permissions, retry processing, view audit of other users, or fetch a draft. Those routes exist
for the Knowledge UI and stay behind UI-only permissions.

If a write tool is added later it follows Ticketing: listed in the gateway `WRITE_TOOLS` set,
gated by pending-action confirmation in chat, **and** re-authorised here.

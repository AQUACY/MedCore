# J — Implementation Plan

Substantial code starts only after this pack is signed off. The specification's own staging
(§57) is the backbone: **do not sacrifice governance to demonstrate AI**. Hybrid retrieval and
in-app Q&A are designed from day one (locked decisions) but they degrade if Ollama is missing,
and they ship after the controlled-document core actually works.

## J.1 Phases

```text
MVP                 Enterprise knowledge layer           AI layer
governance first    discovery + compliance               one connector, same engine
──────────────      ─────────────────────────            ──────────────────────────
auth, roles         OCR path                             knowledge_session.py
departments         hybrid ranking on                    knowledge_client.py
types, metadata     top of the existing engine           tool schemas
upload + storage    relationships UI                     orchestrator intent
version control     review dashboard                     connected_apps.knowledge
basic sequential    acknowledgements
workflow + evidence advanced grants
publish / effective compliance dashboards
keyword search      analytics + knowledge gaps
document viewer     version comparison UI
audit chain         parallel / delegate / SLA
                    table-aware chunks (hardened)
```

The Knowledge Engine *module* exists in MVP (query analysis, keyword, permission predicate,
evidence objects) so Enterprise does not invent a second search product. Semantic, rerank
weights, and `/ask` light up when the adapters are ready — they do not fork the architecture.

## J.2 MVP — exit criteria

A staff member can sign in, find an **effective** SOP by title or document ID, open the viewer,
see owner / version / status / effective date, and download the original. An author can create
a draft, upload a PDF, submit it, a department head can approve with a comment, an approver can
publish, and the previous version is superseded rather than overwritten. An unauthorised user
searching for a restricted title gets nothing, and fetching its ref returns 404. Every one of
those actions is in the audit chain.

Concrete scope:

| Slice | Done when |
|---|---|
| Scaffold | `medcore-knowledge/backend` and `frontend` run on 8011 / 5175; Alembic revision 001 creates the full schema (even unused Enterprise tables — cheaper than rewriting later); seed users, roles, types, classifications, two workflows, one facility, departments |
| Auth | Ticketing-shaped login/me; AccessContext; `require_permission` |
| Governance | Document + version + file + markdown; configurable types; document_ref generator; current vs latest pointers; the D.6 effective-swap transaction |
| Workflow | Sequential default + governed definitions; submit / approve / reject / request-revision / publish; immutable evidence |
| Ingestion | Magic-byte validation, local storage, SHA-256 duplicates, PyMuPDF + python-docx extract, heading chunking, keyword index jobs, processing status + retry |
| Search | Identifier, keyword, facets, permission predicate, default `status=effective` |
| Viewer | Metadata, version banner, approval timeline, in-document search, download |
| Audit | Append-only hashed chain, including denied access |
| Frontend | Search, document, my-work (drafts + inbox), admin (types, users, jobs). Design tokens copied from `medcore-ai`. vue-router + Pinia. |

Out of MVP on purpose: OCR, embeddings, `/ask`, acknowledgements, review escalations,
relationship editor, analytics, MedCore AI connector, parallel approval, ClamAV.

MVP is still *useful without AI*. That is the bar.

## J.3 Enterprise — exit criteria

The same staff member can ask a natural-language question inside Knowledge and land on the
right section of the right effective document, including from a scanned PDF if Tesseract is
installed. Owners see overdue reviews. A new version of a required policy re-opens
acknowledgements. Management can see acknowledgement completion by department. Relationships
show on the document page. Zero-result searches appear as knowledge-gap candidates.

| Slice | Done when |
|---|---|
| OCR port | Scanned PDFs become searchable when Tesseract is present; otherwise `ocr_unavailable` and retry |
| Hybrid | `nomic-embed-text` embeddings; semantic stage; rerank; graceful disable |
| Ask | `POST /ask`, grounding gate, citations, refusal, view-source deep link |
| Relationships | CRUD + inverse pairs + "related knowledge" panel + semantic neighbours labelled "similar" |
| Reviews | Dashboard 90/30/now/overdue; notifications via the job/scheduler path; no auto-unpublish |
| Acknowledgements | Assign by user/department/role; version-keyed; staff "I have read"; management drill-down |
| Permissions | Per-document grants with expiry; job-category targeting |
| Workflow extras | Parallel stages, delegation, SLA escalation |
| Comparison | Version diff UI |
| Analytics | Search log, zero-result clusters, knowledge_gaps table and admin view |

## J.4 AI layer — exit criteria

A user in MedCore AI can ask "what's the current medication error SOP?" and receive the same
citation a Knowledge user would, under the same permissions, without the gateway touching the
Knowledge database.

| Slice | Done when |
|---|---|
| `knowledge_session.py` | Sign-in at gateway login, token in memory, sign-out clears it |
| `knowledge_client.py` | httpx, `_TOOLS`, `{ok, result\|error}`, `NOT_CONNECTED` |
| Tools | The H.8 list; read-only; trimmed payloads |
| Orchestrator | `"knowledge"` intent; `connected_apps.knowledge` |
| Registry | `connector_ready: True` in `runtime_config.py` |
| Governance | No approve/publish/delete tools; drafts never returned as policy |
| Grounding test | Held-out questions; answers cite retrieved chunks; refusal when evidence is thin |

## J.5 Suggested first implementation slices (once signed off)

Order that keeps each slice demoable:

1. Backend scaffold, Alembic 001, seed, health, auth.
2. Documents + versions + ref generator + local storage + upload validation.
3. Lifecycle transitions + sequential workflow + evidence + audit chain.
4. Extraction + chunking + keyword index + worker.
5. Search API + permission predicate + facets.
6. Frontend shell (design tokens, router, auth) + Search + Document viewer + My work.
7. Admin: types, workflows, processing retry.

Stop there and use it. Then Enterprise, then the connector.

## J.6 Testing, mapped to §58

| Class | MVP | Later |
|---|---|---|
| Functional workflows | create → submit → reject → resubmit → approve → publish → effective → supersede | parallel, delegate, ack, review |
| Permissions | restricted doc absent from search and 404 by ref; draft invisible to reader; connector token cannot exceed user | grants, job categories |
| Versions | reader sees 3.0 while 4.0 is draft; effective swap is atomic; no overwrite of approved bytes | comparison hunks |
| Search | exact ref, phrase, misspelling (fuzzy), filter, empty query browse | synonym/semantic, scanned PDF, large doc |
| Security | magic-byte reject, oversize, duplicate 409, IDOR on file URL, rate-limit login | malware adapter |
| Failure | extract fail → status + retry; Ollama down → keyword still works | OCR fail, embed fail, dead letter |
| AI grounding | — | refusal without evidence; citation matches chunk; no general-medical fallback |

Permission tests are written as API tests with two users, not as UI clicks. Version tests assert
`current_version_id` and that the reader search fixture does not contain the draft label.

## J.7 What "sign-off" means

This pack is ready to implement against when you are satisfied that:

- The document vs file distinction, lifecycle graph, and "current = stored pointer" rule are right.
- Roles vs workflow stages are the right split for this hospital.
- 404-not-403, and permissions-inside-retrieval, are accepted as v1 security behaviour.
- MVP without OCR / Q&A / connector is an acceptable first ship.
- Port 8011, MySQL, local disk, database job queue, and Ollama-on-loopback are accepted for
  this deployment, with the ports in document 00 as the swap path.

Open configuration questions that do not block the architecture, but should be answered before
seed data is written, are in the next section.

## J.8 Signed-off configuration (2026-08-15)

| # | Answer |
|---|---|
| 1 | Facility-prefixed. `{facility.document_prefix}-{dept.code}-{type.code}-{seq:03d}`. Prefix is configured on the facility record (seed: `AGH`). Second segment is the originating department. |
| 2 | Seeded facility and department list as designed (Pharmacy, Nursing, Medical, Laboratory, HR, ICT, Quality Assurance, Administration). |
| 3 | Default review period **12 months**. Overdue review **flags the dashboard only** — it does not change lifecycle state. |
| 4 | Each department has a head. The head may designate another user as department approver; that person approves SOPs/policies for the department. Workflows resolve to the designate, else the head. |
| 5 | Seed clearly-marked sample policies/SOPs (not real hospital policy). |
| 6 | Pack approved. Implementation starts at J.5 slice 1. |

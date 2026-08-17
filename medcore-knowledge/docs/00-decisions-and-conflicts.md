# 00 — Decisions & Conflicts Register

Read this before the other documents. It records what is locked, and every point where the
specification collides with the existing MedCore codebase or with an earlier decision. Per the
development directive, conflicts are documented with a migration strategy rather than resolved
silently into technical debt.

---

## 1. Locked decisions

| Area | Decision |
|---|---|
| Independence | Standalone app: own database, own users, own storage, own API, own audit trail. Usable without MedCore AI. |
| Backend | FastAPI + SQLAlchemy 2.0 (sync) + MySQL `medcore_knowledge` via PyMySQL |
| Frontend | Vue 3 + Vite + TypeScript, reusing the locked `medcore-ai` design system |
| Auth | Own users table, JWT (python-jose) + bcrypt (passlib), same credentials as the MedCore account so the gateway can act as the real user |
| Search | Hybrid from day one: keyword + semantic + metadata + permission filtering + reranking |
| Embeddings | Ollama `nomic-embed-text` at `127.0.0.1:11434`; chat model for grounded answers |
| Q&A ownership | Knowledge runs its own retrieval and answering; MedCore AI calls into it |
| Content | Uploaded files (PDF/DOCX/images) **and** natively authored Markdown, both governed identically |
| Roles | reader → author → reviewer → approver → admin, plus department scoping |
| Backend port | **8011** |
| Frontend port | 5175 |
| Connector | Built after the standalone app works end to end |
| Document ID | `{facility.document_prefix}-{department.code}-{type.code}-{seq:03d}` e.g. `AGH-PHARM-SOP-001`. Prefix is set on the facility record when the hospital is configured, not hard-coded. |
| Review | Default period **12 months**. An overdue review is a dashboard flag only — it does not change lifecycle state. |
| Department approval | Each department has a `head_user_id` and an optional `approver_user_id`. The head may designate another user as the department approver. Workflows resolve to the designated approver, falling back to the head. |

---

## 2. Conflicts and resolutions

### C1 — Port: 8011, not 8012

**Conflict.** 8012 was proposed earlier, but the gateway's system catalog already reserves
`http://127.0.0.1:8011` for Knowledge and `8012` for ClaimIT
(`services/gateway/app/services/runtime_config.py`).

**Resolution.** Knowledge binds **8011**. The env key `KNOWLEDGE_BASE_URL` already exists in the
gateway settings, so no gateway change is needed to point at us.

---

### C2 — Visibility: restricted documents must not leak their existence

**Conflict.** An earlier decision said "any signed-in user may read all published content in
v1." The specification (§33) requires that unauthorised users do not even receive metadata
revealing that a restricted document exists.

**Resolution — the specification wins, with staged depth.** Access control is applied *inside*
the retrieval layer, never as a post-filter and never as an instruction to the LLM.

- **MVP:** every query is scoped by an authorisation predicate derived from classification +
  department + role. `public` and `internal` are readable by all authenticated staff;
  `restricted` and `confidential` require an explicit grant. Non-matching documents are absent
  from results, counts, facets, and related-document lists, and their IDs return `404`, never
  `403` (a `403` confirms existence).
- **Enterprise:** per-document and per-user grants, job-category targeting, facility scoping.

This is a security boundary, so it is not deferred — only its granularity is.

---

### C3 — Vector storage: MySQL JSON will not reach the stated scale

**Conflict.** Storing embeddings as JSON in MySQL and scoring cosine similarity in Python was
accepted earlier. §50 requires designing for tens of thousands of documents. Brute-force cosine
over, say, 400k chunks in Python is roughly a second or more per query and grows linearly —
acceptable for a pilot, not for the stated target.

**Resolution.** Introduce a `VectorIndex` port with two adapters:

- `MySQLVectorIndex` (default, v1) — vectors stored as `float32` bytes in a `BLOB`, loaded into
  a process-resident NumPy matrix at startup and updated incrementally. Candidate set is first
  narrowed by the keyword and metadata stages, so cosine runs over hundreds of chunks, not the
  whole corpus. No new infrastructure.
- `ExternalVectorIndex` — pgvector or Qdrant, same interface.

**Migration trigger.** Move to the external adapter when any holds: > 150k chunks; p95 semantic
stage > 400 ms; embedding matrix RSS > 2 GB. Re-embedding is unnecessary — vectors are stored in
the database of record and can be replayed into any index.

---

### C4 — Object storage vs local disk

**Conflict.** §3 shows dedicated object storage; the dev environment has a local filesystem.

**Resolution.** A `DocumentStorage` port with `LocalFileSystemStorage` (v1, content-addressed
paths under `storage/`) and `S3CompatibleStorage` (MinIO/S3, later). Files are **never** served
as static assets — every download is authorised per request and audited, so swapping the backend
does not change the security model. Signed short-lived download URLs arrive with the S3 adapter.

---

### C5 — Search engine as separate infrastructure

**Conflict.** §3 shows a dedicated search engine; MVP uses MySQL `FULLTEXT`.

**Resolution.** A `KeywordIndex` port. `MySQLFullTextIndex` v1 (InnoDB `FULLTEXT` with boolean
mode, plus exact `document_ref` matching); `OpenSearchIndex` later. Ranking, faceting and
permission filtering live in the application's retrieval service, not in the engine, so the
engine is replaceable.

---

### C6 — Background jobs: no Redis in this environment

**Conflict.** §26 requires asynchronous ingestion. The Ticketing backend declares `redis` and
`rq` in `requirements.txt` but never imports them; its actual worker is a `while True:
time.sleep(60)` loop. Copying that pattern gives no retries, no visibility, and no failure
recovery — all of which §53 and §54 explicitly require.

**Resolution — deliberate improvement over the existing codebase.** A database-backed job queue:
a `jobs` table with status, attempts, `next_run_at`, error text and payload, claimed by workers
using `SELECT ... FOR UPDATE SKIP LOCKED`. Gives durability, retry with backoff, visible
per-document processing status, and an administrator retry action, with zero new infrastructure.
The `JobQueue` interface allows a later swap to RQ/Celery if Redis is introduced.

---

### C7 — Migrations: real Alembic, not `create_all` + ad-hoc `ALTER TABLE`

**Conflict.** Both the gateway and Ticketing build their schema with
`Base.metadata.create_all()` plus hand-written `ALTER TABLE` patches
(`app/core/schema_patch.py`), and Ticketing's single Alembic revision is an empty placeholder.

**Resolution — deliberate divergence.** A system whose purpose is auditability cannot have an
unversioned schema; "what did the database look like when that document was approved?" must be
answerable. Knowledge uses real Alembic revisions from the first commit. `create_all` is used
only in tests. This diverges from the house pattern intentionally and is worth back-porting.

---

### C8 — Identity: how the gateway signs in as the user

**Constraint, not conflict.** The gateway holds no downstream passwords; at login it forwards the
user's credentials to each app and keeps that app's token in memory
(`services/gateway/app/services/ticketing_session.py`).

**Resolution.** Knowledge exposes Ticketing-shaped auth so the future `knowledge_session.py` is a
near-copy of `ticketing_session.py`:

- `POST /api/v1/auth/login/json` → `{access_token, refresh_token, token_type: "bearer"}`
- `POST /api/v1/auth/login` (OAuth2 form) for parity
- `GET /api/v1/auth/me` → profile including roles, permissions, department, facility
- `GET /health` unauthenticated, for the registry probe

Knowledge seeds the same usernames as the rest of MedCore. A MedCore user with no Knowledge
account simply reports "not connected" — chat still works.

---

### C9 — Roles vs approval workflow are different concepts

**Conflict.** Four base roles were agreed, but §11 and §41 require configurable multi-stage
chains (Department Head → QA → Clinical Governance → Medical Director).

**Resolution.** Separate the two. *Roles* grant capabilities (`document.create`,
`document.approve`). *Workflow stages* name an approving authority resolved at runtime to
specific users — by role, by department role, or by named user. A hospital can therefore add a
"Clinical Governance" stage without inventing a new application role. See documents C and E.

---

### C10 — Configurable types and classifications, never hard-coded

**Conflict.** §6 requires administrators to add document types; §34 forbids hard-coding
classifications. The house style in Ticketing already avoids SQL enums, using string codes and
lookup tables.

**Resolution.** `document_types`, `classifications`, `relationship_types`, `lifecycle_states` and
`workflow_definitions` are all seeded database rows, not Python enums. Seeded rows carry
`is_system = true` so they cannot be deleted, only deactivated.

---

### C11 — Native Markdown articles inside a file-centric model

**Conflict.** Earlier scope included Markdown articles, FAQ cards and version history. The
specification is centred on controlled files.

**Resolution.** The distinction is on `DocumentVersion.content_source`: `file` or `markdown`.
Both flow through the same lifecycle, approval evidence, chunking, indexing and citation
machinery. FAQ/knowledge cards are simply a seeded document *type* with `markdown` content — not
a parallel subsystem.

---

### C12 — OCR and malware scanning need binaries that may not be present

**Conflict.** §25 requires OCR; §37 requires malware scanning. Tesseract and ClamAV are external
binaries not currently installed.

**Resolution.** Both are ports with honest defaults.

- `TextExtractor`: PyMuPDF for digital PDFs and `python-docx` for Word need no binaries. OCR via
  `pytesseract` activates only if Tesseract is on `PATH`; otherwise the document is marked
  `ocr_unavailable`, stays visible to administrators as a processing warning, and is queued for
  reprocessing rather than silently indexed as empty.
- `MalwareScanner`: default performs magic-byte type verification (never trusting the
  extension), an allowlist, and size caps, and records `scan_status = "not_scanned"` in the
  audit trail. A `ClamAVScanner` adapter slots in unchanged. The system never records a file as
  scanned when it was not.

---

### C13 — Digital signatures: design for, do not implement

Per §13, no legally significant e-signature is implemented. What ships: SHA-256 file hashes,
immutable approval evidence rows with signatory identity, role, timestamp, version, stage and
comments, plus an append-only audit chain. Cryptographic signing can bind to those rows later
without a schema rewrite.

---

### C14 — Frontend needs a router and a store; `medcore-ai` has neither

**Conflict.** `medcore-ai` is a prototype shell: navigation is a `ref<View>` in `App.vue` and
there is no Pinia. Knowledge has deep-linkable documents, versions, sections and filtered
searches.

**Resolution — deliberate divergence, visually invisible.** Knowledge adds `vue-router` (URLs
like `/documents/PHARM-SOP-001/v3.0?page=8`) and Pinia for auth, search and filter state. The
*design system* is reused verbatim: `style.css` tokens, Sora/Outfit, glass panels, teal-on-ink,
`motion-v` patterns, and the `medcore-ai-theme` localStorage key. Token names and the light/dark
pairing are not changed, per the locked design rules. Session keys are namespaced
`medcore_knowledge_*` so the two apps do not share tokens.

---

### C15 — Two indexes must never disagree with governance

**Risk called out in the brief.** If the retrieval index lags the lifecycle, MedCore Knowledge and
MedCore AI can quote different versions.

**Resolution.** There is exactly one retrieval engine, inside Knowledge; MedCore AI has no index
of its own. Lifecycle transitions emit domain events that enqueue index jobs in the same
transaction, and every retrieval result carries the version's live lifecycle state, which is
re-checked at answer assembly. A superseded chunk that is still indexed cannot be cited as
current, because authority is resolved from the database, not from the index.

---

### C16 — Grounding: refusal is a feature

Answer generation is permitted only from retrieved, permitted, currently-effective evidence. If
evidence is insufficient, the system says it could not find authoritative information and offers
the closest documents and a "report a knowledge gap" action. It must never fall back on general
medical knowledge. The evidence bundle carries an internal grounding assessment (sections found,
source authority, version currency) that gates generation before the model is called.

---

### C17 — Deletion

No hard delete of controlled documents through any API path, including administrative ones.
Retention category, retention period, archive date, legal hold and disposal eligibility are
modelled; actual disposal requires an explicit governance action outside normal application flow.

---

### C18 — Document numbering is facility configuration, not a constant

The identifier is assembled at create time from live rows: facility prefix + originating
department code + document type code + a per-combo sequence. Changing the facility prefix
later affects **new** documents only; existing `document_ref` values are immutable identity.
A `document_ref_counters` table makes allocation atomic under concurrent authors.

### C19 — Overdue review is a signal, not a state change

§14 forbids auto-invalidating a document when its review date passes, unless management
explicitly configures that. v1 does not offer that configuration: `next_review_date` in the
past marks the review cycle `overdue` for the dashboard and notifications. `current_version_id`
and `lifecycle_state` stay `effective`. Retrieval continues to cite the document as current.

### C20 — Department head ≠ department approver

A department always has a head. The head may appoint another user as that department's
approver (`departments.approver_user_id`). Workflow assignment rule `department_approver`
resolves to `approver_user_id` if set, otherwise `head_user_id`. Only the head (or
`org.manage`) may change the designated approver. This is how a Head of Pharmacy delegates SOP
approval without giving away department-head status.

---

## 3. External prerequisites

| Prerequisite | Needed for | If missing |
|---|---|---|
| MySQL database `medcore_knowledge` | Everything | App will not start |
| Ollama + `nomic-embed-text` | Semantic search, Q&A | Keyword search still works; semantic disabled with a clear admin warning |
| Ollama chat model | Grounded answers | Search works; Q&A disabled |
| Tesseract OCR (optional) | Scanned PDFs | Scanned docs flagged `ocr_unavailable`, retryable |
| ClamAV (optional) | Malware scanning | Type/size validation only; audit records "not scanned" |

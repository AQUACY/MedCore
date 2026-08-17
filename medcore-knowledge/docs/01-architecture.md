# A — Architecture

## A.1 System context

```text
     Hospital staff                          Hospital staff
   (browser, direct)                     (conversational, via AI)
          │                                        │
          ▼                                        ▼
 ┌──────────────────────┐               ┌──────────────────────┐
 │ Knowledge Web UI     │               │ MedCore AI UI :5173  │
 │ Vue 3 + Vite  :5175  │               └──────────┬───────────┘
 └──────────┬───────────┘                          │
            │ REST + JWT                           ▼
            │                            ┌──────────────────────┐
            │                            │ MedCore AI Gateway   │
            │                            │ FastAPI       :8004  │
            │                            │ knowledge_client.py  │
            │                            └──────────┬───────────┘
            │                                       │ REST + the user's
            │                                       │ Knowledge JWT
            ▼                                       ▼
 ┌───────────────────────────────────────────────────────────────┐
 │                MEDCORE KNOWLEDGE API  :8011                   │
 │                       (this app)                              │
 └───────────────────────────────────────────────────────────────┘
```

Both entry points terminate at the same API and the same retrieval engine. The gateway carries
the *user's* Knowledge token, so MedCore AI can never see more than the user could see by
signing in directly (§47).

## A.2 Internal architecture

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                        MEDCORE KNOWLEDGE                                │
│                                                                         │
│  API LAYER (FastAPI, /api/v1)                                           │
│  auth · documents · versions · workflow · search · ask · admin · audit  │
│      │                                                                  │
│  ────┼──────────────────────────────────────────────────────────────    │
│      ▼                                                                  │
│  APPLICATION SERVICES                                                   │
│  ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌──────────────────────┐  │
│  │ Governance │ │  Workflow  │ │ Compliance │ │  Knowledge Engine    │  │
│  │  service   │ │   engine   │ │  service   │ │  (retrieval + RAG)   │  │
│  │ lifecycle  │ │  stages    │ │ acknow-    │ │  ┌────────────────┐  │  │
│  │ versions   │ │  evidence  │ │ ledgements │ │  │ Query analysis │  │  │
│  │ ownership  │ │  delegation│ │ reviews    │ │  ├────────────────┤  │  │
│  │ relations  │ │  escalation│ │ analytics  │ │  │Keyword │Semantic│ │  │
│  └─────┬──────┘ └─────┬──────┘ └─────┬──────┘ │  ├────────┴───────┤  │  │
│        │              │              │        │  │   Reranking    │  │  │
│        │              │              │        │  ├────────────────┤  │  │
│        │              │              │        │  │ Metadata filter│  │  │
│        │              │              │        │  ├────────────────┤  │  │
│        │              │              │        │  │Permission filt.│  │  │
│        │              │              │        │  ├────────────────┤  │  │
│        │              │              │        │  │Evidence bundle │  │  │
│        │              │              │        │  ├────────────────┤  │  │
│        │              │              │        │  │Grounded answer │  │  │
│        │              │              │        │  └────────────────┘  │  │
│        │              │              │        └──────────┬───────────┘  │
│  ──────┴──────────────┴──────────────┴───────────────────┴───────────   │
│                                                                         │
│  PORTS (swappable adapters — see register C3/C4/C5/C6/C12)              │
│  DocumentStorage · KeywordIndex · VectorIndex · JobQueue ·              │
│  TextExtractor · MalwareScanner · EmbeddingProvider · LLMProvider       │
│                                                                         │
│  ──────────────────────────────────────────────────────────────────     │
│                                                                         │
│  INFRASTRUCTURE                                                         │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌────────────────┐  │
│  │ MySQL        │ │ File storage │ │ Job workers  │ │ Ollama         │  │
│  │medcore_      │ │ content-     │ │ ingestion,   │ │ nomic-embed-   │  │
│  │knowledge     │ │ addressed    │ │ indexing,    │ │ text + chat    │  │
│  │governance,   │ │ SHA-256      │ │ reviews,     │ │ 127.0.0.1:11434│  │
│  │chunks,vectors│ │ originals    │ │ escalations  │ │                │  │
│  │audit         │ │              │ │              │ │                │  │
│  └──────────────┘ └──────────────┘ └──────────────┘ └────────────────┘  │
└─────────────────────────────────────────────────────────────────────────┘
```

### Why the Knowledge Engine is one component

The brief's most consequential architectural instruction is that retrieval must be a service
*inside* Knowledge, used identically by the web UI and by MedCore AI. That is what prevents the
hospital from having two versions of its own knowledge. Governance sits in front of retrieval,
never behind it: the engine receives an authorisation context and applies it while querying, so
no unpermitted content ever enters an evidence bundle.

## A.3 Processes

| Process | Command | Purpose |
|---|---|---|
| API | `uvicorn app.main:app --port 8011` | HTTP surface, synchronous work |
| Worker | `python -m app.worker` | Ingestion, indexing, embedding, retries |
| Scheduler | `python -m app.scheduler` | Review-due sweeps, escalations, analytics rollups |
| Frontend (dev) | `npm run dev` | Vite on 5175, proxying `/api` → 8011 |

Worker and scheduler are separate processes so a slow OCR job can never block an HTTP request
(§26), and so ingestion capacity scales by running more workers.

## A.4 Backend layout

Mirrors the Ticketing backend's module conventions (`core` / `shared` / `modules/<feature>` with
`models`, `schemas`, `routers`, `services`), with Alembic used for real (register C7).

```text
backend/
├── alembic/                  real, versioned migrations
├── app/
│   ├── main.py               FastAPI app, lifespan, router registration
│   ├── worker.py             job queue consumer
│   ├── scheduler.py          periodic governance sweeps
│   ├── core/
│   │   ├── config.py         pydantic-settings, .env
│   │   ├── database.py       engine, SessionLocal, Base, get_db
│   │   ├── security.py       bcrypt, JWT encode/decode
│   │   ├── deps.py           get_current_user, require_permission, AccessContext
│   │   └── events.py         domain events → job enqueue
│   ├── shared/
│   │   ├── models/           user, role, permission, department, facility, audit, job
│   │   ├── services/         audit, seed, access
│   │   └── routers/          auth, health, admin
│   ├── modules/
│   │   ├── governance/       documents, versions, metadata, relationships, ownership
│   │   ├── workflow/         definitions, stages, instances, approval evidence
│   │   ├── ingestion/        upload, validation, extraction, OCR, chunking
│   │   ├── retrieval/        query analysis, keyword, semantic, rerank, evidence
│   │   ├── answering/        grounded Q&A, citations, refusal
│   │   ├── compliance/       reviews, acknowledgements, distribution, dashboards
│   │   ├── analytics/        search telemetry, knowledge gaps
│   │   └── connector/        AI-facing endpoints and response shaping
│   └── adapters/             storage, keyword_index, vector_index, extractor,
│                             scanner, embeddings, llm, job_queue
└── storage/                  content-addressed originals (gitignored)
```

## A.5 Frontend layout

```text
frontend/
├── vite.config.ts            port 5175, proxy /api → 127.0.0.1:8011
└── src/
    ├── style.css             design tokens copied verbatim from medcore-ai
    ├── router/               vue-router; deep links to documents/versions/sections
    ├── stores/               Pinia: auth, search, filters, viewer
    ├── lib/api.ts            typed fetch client, medcore_knowledge_* session keys
    ├── components/           glass primitives, filters, cards, viewer, answer panel
    └── views/
        ├── SearchView        search + facets + AI answer panel
        ├── DocumentView      viewer, metadata, versions, approvals, related
        ├── MyWorkView        drafts, approvals awaiting me, my acknowledgements
        ├── GovernanceView    owner + management dashboards, review calendar
        └── AdminView         types, classifications, workflows, users, jobs
```

Two personalities, one shell (§55): staff see *search → find → verify → use*; governance users
see *govern → approve → monitor → audit*. Navigation surfaces are role-driven, so a reader never
meets workflow vocabulary.

## A.6 Connector to MedCore AI (built after standalone works)

On the gateway side this is a near-copy of the Ticketing connector:

| Gateway file | Contents |
|---|---|
| `app/services/knowledge_session.py` | Per-user in-memory Knowledge token, obtained at gateway login |
| `app/services/knowledge_client.py` | httpx calls, `_TOOLS` map, `{ok, result|error}` envelope, `NOT_CONNECTED` |
| `app/routers/auth.py` | `sign_in`/`sign_out`, `connected_apps["knowledge"]` |
| `app/services/connector_client.py` | Route `KNOWLEDGE_TOOLS` to the Knowledge client |
| `app/services/ai_tools.py`, `orchestrator.py` | Tool schemas, `"knowledge"` intent |
| `app/services/runtime_config.py` | Flip `connector_ready` to `True` |

No gateway change is required to *reach* us: `KNOWLEDGE_BASE_URL` and the registry entry for
port 8011 already exist.

## A.7 Backup, recovery and observability

Four things must be backed up together, because a mismatch between them breaks either governance
or search: the MySQL database, the file storage tree, the search/vector index state, and the
configuration (types, classifications, workflow definitions). Files are content-addressed by
SHA-256, so file storage restores are verifiable against database rows; the search and vector
indexes are fully rebuildable from the database, so they are recovery *conveniences*, not
sources of truth. Recovery expectations (RTO/RPO) are stated separately from backup frequency,
per §52.

Observability (§53) is concrete rather than aspirational: every ingestion job carries a status,
attempt count, duration and error text; an administrator screen answers "why is this document not
searchable?" directly, and offers retry, replace-file, and re-index actions (§54).

## A.8 Multi-facility readiness

`facility_id` exists on facilities, departments, users, documents and access grants from the
first migration, with a single seeded facility. No query assumes one facility, so a second
hospital is configuration rather than a schema change (§51).

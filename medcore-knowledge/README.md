# MedCore Knowledge

Enterprise hospital **controlled-document governance and knowledge discovery platform**.

> **Status: MVP in progress — backend API + glass Vue UI.**
> Design pack remains in [`docs/`](docs/).

## What this is — and is not

This is **not** a cloud drive, file manager, or document uploader. It is a governed
institutional knowledge system where a document is an authoritative controlled object with an
owner, a lifecycle, approval evidence, a version history, a review schedule, a classification,
and a complete audit trail. Storage is a consequence of governance, not the purpose.

The platform answers three questions:

1. What is the official document?
2. What does it currently say?
3. How do I find the relevant knowledge quickly?

## Place in the MedCore ecosystem

```text
                    MEDCORE AI  (gateway :8004)
                    conversational agent
                            │
        ┌───────────────────┼───────────────────┐
        │                   │                   │
  Knowledge connector  Ticketing API       HMS API
        │                :8006              :8010
        ▼
  MEDCORE KNOWLEDGE  :8011      ← this app, fully standalone
  governance · search · hybrid RAG · Q&A
```

MedCore Knowledge runs and is used **without** MedCore AI. MedCore AI reaches it only through
its public, permission-enforcing API — never by querying its database.

Both interfaces are served by one retrieval engine inside this app, so the hospital can never
get two different answers to the same policy question.

## Documents

| # | Document | Covers |
|---|----------|--------|
| 00 | [Decisions & conflicts register](docs/00-decisions-and-conflicts.md) | Locked decisions, spec-vs-reality conflicts, migration strategies |
| A | [Architecture](docs/01-architecture.md) | Components, deployment, storage, workers, connector |
| B | [Domain model](docs/02-domain-model.md) | Entities, relationships, metadata model, schema |
| C | [Permission model](docs/03-permission-model.md) | Roles, permissions, classification gates, visibility |
| D | [Document lifecycle](docs/04-document-lifecycle.md) | States, transitions, guards, effective-version rules |
| E | [Approval workflow engine](docs/05-approval-workflow.md) | Configurable stages, evidence, delegation, escalation |
| F | [Search architecture](docs/06-search-architecture.md) | Keyword + semantic + metadata + permissions + reranking |
| G | [Ingestion pipeline](docs/07-ingestion-pipeline.md) | Upload → validation → extraction → OCR → chunking → embedding |
| H | [API contract](docs/08-api-contract.md) | REST surface and the MedCore AI connector capabilities |
| I | [Security model](docs/09-security-model.md) | AuthN/AuthZ, storage security, integrity, audit |
| J | [Implementation plan](docs/10-implementation-plan.md) | MVP → Enterprise → AI layer, with exit criteria |

Read `00` first: it records every place where this app deliberately differs from, or defers to,
the existing MedCore codebase.

## Planned layout

```text
medcore-knowledge/
├── docs/          design pack (this pack)
├── backend/       FastAPI + MySQL  → http://127.0.0.1:8011
└── frontend/      Vue 3 + Vite + TS → http://127.0.0.1:5175
```

## Setup (backend)

```bash
# XAMPP MySQL
# CREATE DATABASE medcore_knowledge;

cd medcore-knowledge/backend
cp .env.example .env
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt
.venv/Scripts/python -m uvicorn app.main:app --port 8011

# Terminal 2 — UI
cd medcore-knowledge/frontend
npm install
npm run dev
```

Open http://127.0.0.1:5175 — Vite proxies `/api` to the Knowledge API on `:8011`.

Search uses the Knowledge Engine (`POST /api/v1/search`): identifier lookup first, then keyword
(FULLTEXT + title/tags), then `nomic-embed-text` over the permission-narrowed set and a
transparent rerank. If Ollama or the embed model is missing, keyword search still works and
the API sets `semantic_available: false`.
Uploads are stored content-addressed under `backend/storage/` and indexed in the background.

Seeded accounts (same passwords as the rest of MedCore where they overlap):

| Username   | Password         | Role            | Notes |
|------------|------------------|-----------------|-------|
| admin      | Admin@12345      | system_admin    | Full control; can set facility prefix |
| staff1     | Staff@12345      | reader          | Pharmacy staff; cannot see confidential HR |
| tech1      | Tech@12345       | author          | ICT |
| pharmhead  | PharmHead@12345  | author          | Head of Pharmacy; designates the approver |
| pharmappr  | PharmAppr@12345  | approver        | Pharmacy department approver |
| qa1        | Qa@12345         | reviewer        | Quality Assurance |
| nurshead   | NursHead@12345   | author          | Head of Nursing (approves if no designate) |
| hrhead     | HrHead@12345     | approver        | Head of HR |

Sample documents are tagged `sample` and are **not** real hospital policy. Document IDs look like `AGH-PHARM-SOP-001`. Change the facility prefix via `PATCH /api/v1/facilities/{id}` — new documents pick up the new prefix; existing IDs stay.

## Stack

```text
medcore-knowledge/
├── docs/          design pack (this pack)
├── backend/       FastAPI + MySQL  → http://127.0.0.1:8011
└── frontend/      Vue 3 + Vite + TS → http://127.0.0.1:5175
```

- **Backend** — FastAPI, SQLAlchemy 2.0 (sync), MySQL `medcore_knowledge` via PyMySQL, JWT
  (python-jose) + bcrypt (passlib), mirroring the Ticketing backend's conventions.
- **Frontend** — Vue 3 + Vite + TypeScript, reusing the locked `medcore-ai` design system
  (Sora/Outfit, teal-on-ink, glass panels, `motion-v`).
- **AI** — local Ollama at `127.0.0.1:11434`; `nomic-embed-text` for embeddings, the existing
  chat model for grounded answer generation. Requires `ollama pull nomic-embed-text`.
- **Port 8011** — already reserved for Knowledge in the gateway's system catalog.

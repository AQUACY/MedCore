# MedCore — Hospital Staff Support & Knowledge Platform

Phase 1 delivers **MedCore Support**: a production-oriented hospital ticketing / helpdesk module.

Future modules (Learn, Knowledge, AI) are reserved in the architecture but not implemented.

## Stack

- **Backend:** FastAPI + SQLAlchemy + Alembic + MySQL + Redis worker
- **Frontend:** Vue 3 + Quasar + Vite + Pinia
- **Deploy:** Docker Compose

## Quick start (Docker)

```bash
docker compose up --build
```

- Web UI: http://localhost:9000
- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/health

## Pilot users

| Username | Password     | Role         |
|----------|--------------|--------------|
| admin    | Admin@12345  | Administrator |
| staff1   | Staff@12345  | Staff        |
| tech1    | Tech@12345   | Technician   |
| lead1    | Lead@12345   | Support Lead |

## Local development (without Docker UI)

### API (XAMPP MySQL)

1. Start **Apache** and **MySQL** in XAMPP.
2. Ensure database `medcore` exists (phpMyAdmin → New → `medcore`, or the app will need it created first).
3. Edit `backend/.env` for XAMPP defaults:

```env
DATABASE_URL=mysql+pymysql://root@localhost:3306/medcore
```

If you set a MySQL root password in XAMPP, use:

```env
DATABASE_URL=mysql+pymysql://root:YOUR_PASSWORD@localhost:3306/medcore
```

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

On first start the API creates tables and seeds pilot users automatically.

Redis is only required for the escalation worker. You can run the API without Redis for local ticket testing.

### Worker (SLA / escalation)

```bash
cd backend
python -m app.worker
```

## Local development (XAMPP + two terminals)

### 1. Seed / database

Seeding runs **automatically** when the API starts (`create tables` + pilot users).

Your database is already seeded. To run seed again manually:

```bash
cd backend
source .venv/Scripts/activate   # Windows Git Bash
# or: .venv\Scripts\activate
python -m app.seed
```

Pilot logins:

| Username | Password    |
|----------|-------------|
| admin    | Admin@12345 |
| staff1   | Staff@12345 |
| tech1    | Tech@12345  |
| lead1    | Lead@12345  |

### 2. Start API (terminal 1)

```bash
cd backend
source .venv/Scripts/activate
py -m uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

### 3. Start frontend (terminal 2)

```bash
cd frontend
npm install
npm run dev
```

## MedCore AI (local Ollama)

Configure in `backend/.env`:

```env
AI_ENABLED=true
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2
```

Ensure Ollama is running and the model is pulled (`ollama pull llama3.2`).

- **Pre-ticket chat (staff, no login):** http://localhost:9000/help  
- **Support ticket AI:** open a ticket in `/app` → MedCore AI panel  
- **Health:** `GET /api/v1/ai/health`  

Hospital Knowledge RAG is stubbed for later — not required for ticketing AI.

## What Phase 1 includes

- Auth (JWT) + RBAC (staff / technician / support_lead / admin)
- Departments, locations, support teams
- Configurable categories, priorities, SLA & escalation rules
- Ticket lifecycle: create → acknowledge → assign → progress → resolve → confirm/reopen
- Public comments & internal notes
- Secure attachments
- In-app notifications (email/SMS stubs ready)
- Role dashboards + management reports
- Audit trail

## Repository layout

```
backend/app/core/           # config, security, db
backend/app/shared/         # users, org, audit, notifications
backend/app/modules/support # ticketing domain
backend/app/modules/learn|knowledge|ai  # future placeholders
frontend/src/modules/support
```

## Security notes for pilot

- Change `SECRET_KEY` and seed admin password before any real deployment
- Serve behind HTTPS in production
- Restrict upload types/sizes (configured in settings)
- Attachments are access-controlled via authenticated API download

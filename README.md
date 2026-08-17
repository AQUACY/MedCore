# MedCore

Hospital digital ecosystem: **MedCore AI** (orchestration) + independent connected applications.

## Architecture

```text
MedCore AI (gateway :8004) ──connector──▶ Ticketing app (:8006)
        │                      └──connector──▶ HMS (:8010)
    medcore_ai DB
```

- MedCore AI never queries another app’s database. It calls each app's public API.
- Ticketing and HMS each enforce their own permissions on every call.
- Connected apps stay standalone: they run, and are used, without MedCore AI.

### How MedCore AI acts for a user

Each connected app owns its users and permissions, so MedCore AI cannot mint tokens for
them. On sign-in, the gateway signs in to Ticketing and HMS with the same credentials and
keeps **those apps' tokens in memory** for the session. Passwords are never stored. Every
tool call then goes out as the real user.

`GET /api/v1/auth/me` reports which apps are connected for the session:

```json
{ "connected_apps": { "ticketing": true, "hms": true } }
```

If a user exists in MedCore AI but not in an app, chat still works — that app's tools
report that the account is not connected.

The Ticketing application lives in [`obsolete/`](obsolete/) (FastAPI + Quasar UI, `medcore`
database). HMS is a separate process (default `http://127.0.0.1:8010`). The Phase 1 stub
that used to live in `services/ticketing` is retired.

## Prerequisites

- Python 3.11+ (project uses local `.venv` per service)
- Node.js 20+
- MySQL (XAMPP): databases `medcore_ai` and `medcore_ticketing`
- [Ollama](https://ollama.com) running locally with at least one chat model

### Ollama (MedCore AI brain)

Gateway talks to Ollama at `http://127.0.0.1:11434`. Default model: `llama3.2:latest` (3B — usable on CPU).

Set a different model in `services/gateway/.env`:

```env
OLLAMA_MODEL=qwen2.5:7b
```

Model guidance:

| Situation | Model |
|---|---|
| CPU-only / no working GPU | `llama3.2:latest` (3B) |
| Working 6 GB+ GPU | `qwen2.5:7b` — best tool calling and conversation |
| Coding tasks only | `qwen2.5-coder:7b` |

`llama3.2:1b` is **not** worth it — on CPU it is barely faster than 3B and much weaker at tool calling.

#### If replies are very slow

Speed is dominated by where Ollama runs, not model choice. Check:

```bash
ollama ps          # PROCESSOR column: GPU or CPU
```

- **`100% CPU`** — Ollama found no usable GPU. On Windows check the GPU is healthy
  (Device Manager error 47 means the discrete GPU was detached and needs a reboot).
- **Orphaned runners** — crashed `llama-server` processes hold GB of RAM and starve new
  loads. Kill them, then retry.
- The gateway already caps reply length, keeps the model warm (`OLLAMA_KEEP_ALIVE`),
  preloads on startup, and only sends the tool schemas relevant to the request.

## Setup

```bash
# Databases (XAMPP MySQL)
# CREATE DATABASE medcore_ai;      -- MedCore AI
# CREATE DATABASE medcore;         -- Ticketing app

# Gateway
cd services/gateway
cp .env.example .env
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt

# Ticketing application
cd ../../obsolete/backend
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt

# UI
cd ../../medcore-ai
npm install
```

## Run

```bash
# Terminal 1 — Ticketing application (own DB, own users)
cd obsolete/backend
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8006

# Terminal 2 — Hospital Management System (own process, default :8010)
# Start your HMS so http://127.0.0.1:8010/health responds

# Terminal 3 — MedCore AI Gateway
cd services/gateway
.venv/Scripts/python -m uvicorn app.main:app --port 8004

# Terminal 4 — MedCore AI UI
cd medcore-ai
npm run dev
```

Sign in with an account that exists in **MedCore AI** and in the apps you want to reach
(Ticketing and/or HMS). HMS login uses the same username and password as this MedCore AI
account.

The gateway is run without `--reload` on purpose: the reloader has been unreliable on this
setup and can keep serving stale code. Restart it manually after changing gateway code.

Open http://127.0.0.1:5173

Vite proxies `/api` → gateway `:8004`.

### Seed users

| Username | Password     | Notes                          |
|----------|--------------|--------------------------------|
| admin    | Admin@12345  | Hospital-wide ticket stats     |
| tech1    | Tech@12345   | Technician                     |
| staff1   | Staff@12345  | Own-scope tickets only         |

HMS has its own user table. If those passwords do not exist in HMS, MedCore AI still
signs in — HMS tools will say the HMS account is not connected until the credentials match.

### Try

- Casual chat: “What can you help me with?”
- “How many tickets do I have?”
- “How many users are on the HMS?” (uses HMS staff, not Ticketing)
- Click the HMS card (or the HMS focus chip in chat) so “how many users?” stays on HMS
- “How many tickets are currently open across the hospital?” (admin/tech only)
- “Create a ticket for the pharmacy printer” → Approve / Cancel
- Systems view → live connector registry

## Design

Locked light/dark UI system: [`medcore-ai/DESIGN.md`](medcore-ai/DESIGN.md)

## Connecting another app

Each new app (Knowledge, ClaimIT) follows the Ticketing / HMS pattern:

1. The app runs standalone with its own database, users, and permissions.
2. Add a client in `services/gateway/app/services/` that maps tools onto that app's API.
3. Add its tool schemas in `ai_tools.py` and route the intent in `orchestrator.py`.
4. Obtain the user's token for that app the same way (`ticketing_session.py`, `hms_session.py`).

# MedCore server setup — Ticketing + Knowledge

Run this on the hospital PC that already hosts **HMS**. You do **not** install or start HMS again. This guide covers Ticketing, Knowledge, Tesseract OCR, and the Ollama models those two apps need.

MedCore AI (gateway + chat UI) is included so staff can talk to Ticketing and Knowledge from one place. Skip that section if you only want the standalone Ticketing and Knowledge screens.

```text
  Browser
     │
     ├─ Ticketing UI     :9000  →  Ticketing API  :8006   (MySQL medcore)
     ├─ Knowledge UI     :5175  →  Knowledge API  :8011   (MySQL medcore_knowledge)
     └─ MedCore AI UI    :5173  →  Gateway        :8004   (MySQL medcore_ai)
                                      │
                    ┌─────────────────┼─────────────────┐
                    ▼                 ▼                 ▼
              Ticketing :8006    Knowledge :8011     HMS :8010  ← already running
                                      │
                                      ▼
                         Ollama :11434  +  Tesseract (OCR)
```

---

## 1. What you need on the PC

| Software | Why | Notes |
|---|---|---|
| **Python 3.11+** | All APIs | One `.venv` per service |
| **Node.js 20+** | Ticketing UI, Knowledge UI, MedCore AI UI | `npm` on PATH |
| **MySQL** (XAMPP is fine) | App databases | HMS already uses this — do not change HMS's database |
| **Git** | Clone / pull this repo | |
| **Ollama** | Embeddings + Q&A + MedCore AI chat | Loopback `127.0.0.1:11434` |
| **Tesseract OCR** | Scanned PDFs / images in Knowledge | Optional for digital PDFs and Word; required for scans |

HMS stays on **`http://127.0.0.1:8010`**. Confirm it still answers:

```bash
curl http://127.0.0.1:8010/health
```

---

## 2. Tesseract (Knowledge OCR)

Knowledge extracts text from digital PDFs and Word files without Tesseract. **Scanned PDFs and images stay unsearchable** until Tesseract is installed. Those versions are marked `ocr_unavailable` and can be retried after install — they are not silently indexed as empty.

The Knowledge API looks for, in order:

1. `tesseract` on `PATH`
2. `C:\Program Files\Tesseract-OCR\tesseract.exe`
3. `C:\Program Files (x86)\Tesseract-OCR\tesseract.exe`

### Windows (this PC)

1. Download the **64-bit installer** from the [UB Mannheim Tesseract builds](https://github.com/UB-Mannheim/tesseract/wiki).
2. Run the installer. Keep the default folder `C:\Program Files\Tesseract-OCR`.
3. On the component page, install at least:
   - **Tesseract**
   - **English** language data (`eng`) — this is what Knowledge uses today
4. Tick **Add to PATH** if the installer offers it. If not, add `C:\Program Files\Tesseract-OCR` to the system `PATH` yourself.
5. **Close and reopen** every terminal (PATH only updates for new sessions).
6. Confirm:

```bash
tesseract --version
```

You should see a version line (5.x is fine). Then:

```bash
where tesseract
```

Expected: `C:\Program Files\Tesseract-OCR\tesseract.exe`

### Linux (if this box is Linux)

```bash
sudo apt update
sudo apt install -y tesseract-ocr tesseract-ocr-eng
tesseract --version
```

### After Tesseract is installed

Restart the Knowledge API (section 7). Then:

```bash
curl http://127.0.0.1:8011/health
```

`"ocr": true` means Knowledge found the binary. `"ocr": false` means it did not — fix PATH, then restart the API.

For documents that were uploaded **before** Tesseract existed: open the document in Knowledge as an admin and **retry indexing**. New uploads of scans will OCR automatically.

---

## 3. Ollama and models to pull

Install Ollama from [https://ollama.com](https://ollama.com) if it is not already on this PC. Start it (Windows: Start menu → Ollama; it should stay in the tray). Confirm:

```bash
ollama --version
curl http://127.0.0.1:11434/api/tags
```

On Windows, run this once so GPU settings survive reboot:

```bash
powershell -ExecutionPolicy Bypass -File scripts/setup-ollama-windows.ps1
```

Then quit Ollama from the tray and start it again from the Start menu.

### Pull these models (required)

Run all three. Disk is roughly **3.5 GB** total.

```bash
# Knowledge — semantic search and embeddings (required for hybrid search)
ollama pull nomic-embed-text

# Knowledge — grounded Ask / Q&A (small, finishes on CPU)
ollama pull qwen2.5:1.5b

# MedCore AI + Ticketing chat via the gateway (3B, usable on CPU)
ollama pull llama3.2:latest
```

| Model | Used by | Purpose | Approx. size | If missing |
|---|---|---|---|---|
| `nomic-embed-text` | Knowledge | Embed uploaded documents; semantic search | ~274 MB | Keyword search still works; `/health` shows `"semantic": false` |
| `qwen2.5:1.5b` | Knowledge | Answer questions from retrieved SOPs | ~986 MB | Search works; Ask / Q&A is disabled or times out |
| `llama3.2:latest` | Gateway (MedCore AI) | Chat + Ticketing / HMS / Knowledge tools | ~2.0 GB | MedCore AI replies that it cannot reach the model |

Confirm they are on disk:

```bash
ollama list
```

You want at least:

```text
nomic-embed-text
qwen2.5:1.5b
llama3.2:latest
```

### Optional — only if this PC has a working 6 GB+ NVIDIA GPU

```bash
ollama pull qwen2.5:7b
```

Then set `OLLAMA_MODEL=qwen2.5:7b` in `services/gateway/.env`. Better tool calling for Ticketing. Do **not** use this as the Knowledge Ask model on CPU — it will time out. Knowledge should stay on `qwen2.5:1.5b`.

Do **not** pull `llama3.2:1b` for the gateway. It is barely faster than 3B and much worse at tool calling. Knowledge may fall back to it only if `qwen2.5:1.5b` is missing.

### Check the GPU vs CPU

```bash
ollama ps
```

The `PROCESSOR` column should say **GPU** (or mixed), not `100% CPU`. If it is 100% CPU, Ollama found no usable GPU — on Windows check Device Manager (error 47 on a discrete GPU usually needs a reboot).

---

## 4. MySQL databases

HMS already has its own database. Create **three more** (empty is fine — each app creates tables and seeds users on first start):

```sql
CREATE DATABASE medcore            CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE medcore_knowledge  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE medcore_ai         CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

| Database | App |
|---|---|
| `medcore` | Ticketing (`obsolete/backend`) |
| `medcore_knowledge` | Knowledge |
| `medcore_ai` | MedCore AI gateway |
| *(HMS's existing DB)* | Leave it alone |

If XAMPP MySQL has a root password, put it in every `DATABASE_URL` below:

`mysql+pymysql://root:YOUR_PASSWORD@localhost:3306/medcore`

---

## 5. Clone and environment files

```bash
# wherever you keep hospital apps on this PC
cd /c/Users/Surface/Documents/GitHub   # or your server path
git clone <this-repo-url> MedCore      # skip if the repo is already here
cd MedCore
```

Copy the example env files, then edit the copies.

### Ticketing — `obsolete/backend/.env`

```bash
cp obsolete/backend/.env.example obsolete/backend/.env
# if there is no .env.example, create obsolete/backend/.env with:
```

```env
DATABASE_URL=mysql+pymysql://root@localhost:3306/medcore
SECRET_KEY=change-me-ticketing-secret-on-this-server
CORS_ORIGINS=http://127.0.0.1:9000,http://localhost:9000
UPLOAD_DIR=uploads
DEBUG=false
SEED_ADMIN_EMAIL=admin@medcore.local
SEED_ADMIN_PASSWORD=Admin@12345
```

Ticketing does **not** need Tesseract or Ollama. Redis is not required for day-to-day tickets.

### Knowledge — `medcore-knowledge/backend/.env`

```bash
cp medcore-knowledge/backend/.env.example medcore-knowledge/backend/.env
```

```env
APP_NAME=MedCore Knowledge
APP_ENV=production
DEBUG=false
SECRET_KEY=change-me-knowledge-secret-key-not-shared
DATABASE_URL=mysql+pymysql://root@localhost:3306/medcore_knowledge
CORS_ORIGINS=http://127.0.0.1:5175,http://localhost:5175
AUTO_MIGRATE=true

OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:1.5b
OLLAMA_EMBED_MODEL=nomic-embed-text

STORAGE_DIR=storage
MAX_UPLOAD_SIZE_MB=50
DEFAULT_REVIEW_PERIOD_MONTHS=12

SEED_ADMIN_EMAIL=admin@medcore.local
SEED_ADMIN_PASSWORD=Admin@12345
SEED_ADMIN_NAME=System Administrator
```

`SECRET_KEY` for Knowledge is **its own**. Do not reuse the gateway secret.

### Gateway — `services/gateway/.env` (only if you run MedCore AI)

```bash
cp services/gateway/.env.example services/gateway/.env
```

```env
SECRET_KEY=change-me-gateway-secret-on-this-server
DATABASE_URL=mysql+pymysql://root@localhost:3306/medcore_ai

TICKETING_BASE_URL=http://127.0.0.1:8006
HMS_BASE_URL=http://127.0.0.1:8010
KNOWLEDGE_BASE_URL=http://127.0.0.1:8011

CORS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:5175,http://localhost:5175

OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=llama3.2:latest
OLLAMA_TIMEOUT_SECONDS=240
OLLAMA_KEEP_ALIVE=30m
OLLAMA_NUM_PREDICT=220
```

HMS is already on `:8010` — leave `HMS_BASE_URL` as above unless HMS listens somewhere else on this PC.

### Ticketing UI — `obsolete/frontend/.env`

```env
VITE_API_URL=http://127.0.0.1:8006
```

---

## 6. Install Python and Node dependencies

Git Bash on Windows (`Scripts`); on Linux use `bin` instead of `Scripts`.

```bash
# Ticketing API
cd obsolete/backend
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt
cd ../..

# Knowledge API
cd medcore-knowledge/backend
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt
cd ../..

# Gateway (skip if you are not running MedCore AI)
cd services/gateway
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt
cd ../..

# Ticketing UI
cd obsolete/frontend
npm install
cd ../..

# Knowledge UI
cd medcore-knowledge/frontend
npm install
cd ../..

# MedCore AI UI (skip if you are not running MedCore AI)
cd medcore-ai
npm install
cd ..
```

`pytesseract` and Pillow install with Knowledge. They do **not** install the Tesseract binary — that is section 2.

---

## 7. Start order

Start **Ollama first**, then the APIs, then the UIs. HMS should already be up.

Do **not** use `--reload` on the server. Restart the process after you change code or `.env`.

### Terminal A — Ticketing API (`:8006`)

```bash
cd obsolete/backend
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8006
```

First start creates tables and seeds `admin` / `staff1` / `tech1`.

### Terminal B — Knowledge API (`:8011`)

```bash
cd medcore-knowledge/backend
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8011
```

First start runs Alembic, seeds users and sample documents, and starts the ingestion worker **inside this process**. You do not need a second Knowledge worker for uploads to index.

### Terminal C — Gateway (`:8004`) — optional, for MedCore AI

```bash
cd services/gateway
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8004
```

### Terminal D — Ticketing UI (`:9000`)

```bash
cd obsolete/frontend
npm run dev
```

### Terminal E — Knowledge UI (`:5175`)

```bash
cd medcore-knowledge/frontend
npm run dev
```

### Terminal F — MedCore AI UI (`:5173`) — optional

```bash
cd medcore-ai
npm run dev
```

| URL | App |
|---|---|
| http://127.0.0.1:9000 | Ticketing |
| http://127.0.0.1:5175 | Knowledge |
| http://127.0.0.1:5173 | MedCore AI chat |
| http://127.0.0.1:8006/health | Ticketing API |
| http://127.0.0.1:8011/health | Knowledge API (`ocr`, `semantic`) |
| http://127.0.0.1:8004/health | Gateway |
| http://127.0.0.1:8010/health | HMS (already running) |

---

## 8. Prove it works

```bash
# Tesseract
tesseract --version

# Models
ollama list
ollama ps

# APIs
curl http://127.0.0.1:8006/health
curl http://127.0.0.1:8011/health
curl http://127.0.0.1:8010/health
# optional:
curl http://127.0.0.1:8004/health
```

Knowledge `/health` should look like:

```json
{
  "status": "ok",
  "app": "MedCore Knowledge",
  "semantic": true,
  "ocr": true
}
```

- `"ocr": false` → Tesseract not on PATH / not installed; restart the API after fixing.
- `"semantic": false` → Ollama down or `nomic-embed-text` not pulled. Keyword search still works.

### Smoke tests in the UIs

1. **Ticketing** — sign in as `staff1` / `Staff@12345`, create a ticket.
2. **Knowledge** — sign in as `admin` / `Admin@12345`, search for a sample SOP, upload a **scanned** PDF and wait until processing is `completed` (not `ocr_unavailable`).
3. **Knowledge Ask** — ask a question that the sample SOP answers. If Ask hangs, confirm `qwen2.5:1.5b` is pulled and `OLLAMA_MODEL=qwen2.5:1.5b`.
4. **MedCore AI** (if running) — sign in with the same username/password. Ask “How many tickets do I have?” and “What does the pharmacy SOP say about …?”. Systems view should show Ticketing, Knowledge, and HMS **online**.

---

## 9. Seed accounts

Use the **same username and password** in Ticketing, Knowledge, MedCore AI, and HMS so the gateway can sign in as that person. If HMS already has different passwords, chat still works — HMS tools will say the account is not connected until the passwords match.

| Username | Password | Ticketing | Knowledge |
|---|---|---|---|
| `admin` | `Admin@12345` | Administrator | system_admin |
| `staff1` | `Staff@12345` | Staff (Pharmacy) | reader |
| `tech1` | `Tech@12345` | Technician (ICT) | author |
| `pharmhead` | `PharmHead@12345` | — | author (Head of Pharmacy) |
| `pharmappr` | `PharmAppr@12345` | — | approver |
| `qa1` | `Qa@12345` | — | reviewer |
| `nurshead` | `NursHead@12345` | — | author |
| `hrhead` | `HrHead@12345` | — | approver |

Change these passwords on a live hospital PC.

---

## 10. Ports (do not collide with HMS)

| Port | Process |
|---|---|
| 3306 | MySQL (shared with HMS) |
| 8010 | HMS — already running |
| 8006 | Ticketing API |
| 9000 | Ticketing UI |
| 8011 | Knowledge API |
| 5175 | Knowledge UI |
| 8004 | Gateway |
| 5173 | MedCore AI UI |
| 11434 | Ollama |

---

## 11. If something is missing

| Symptom | Cause | Fix |
|---|---|---|
| Knowledge health `"ocr": false` | Tesseract not found | Install it, add to PATH, **new** terminal, restart Knowledge API |
| Uploaded scan stays `ocr_unavailable` | No Tesseract at upload time, or image has no readable text | Install Tesseract, then **retry indexing** |
| Knowledge health `"semantic": false` | No `nomic-embed-text` or Ollama down | `ollama pull nomic-embed-text`; start Ollama; restart Knowledge |
| Ask never finishes | Wrong / too-large chat model on CPU | `ollama pull qwen2.5:1.5b` and set `OLLAMA_MODEL=qwen2.5:1.5b` |
| MedCore AI: “can't reach the local Ollama model” | Ollama not running or `llama3.2:latest` not pulled | Start Ollama; `ollama pull llama3.2:latest` |
| MedCore AI: Ticketing / Knowledge “not connected” | User exists in AI but not in that app, or password differs | Create the same username/password in that app |
| Gateway Systems: Knowledge offline | Knowledge API not on `:8011` | Start Knowledge; confirm `KNOWLEDGE_BASE_URL=http://127.0.0.1:8011` |
| Gateway Systems: Ticketing offline | Ticketing API not on `:8006` | Start `obsolete/backend` on 8006 |
| `CREATE DATABASE` fails | MySQL not running | Start MySQL in XAMPP; do not touch the HMS schema |

---

## 12. After a reboot

1. MySQL (XAMPP) and **HMS** — however you already start them.
2. **Ollama** — should auto-start if it is a Windows startup app.
3. Ticketing API → Knowledge API → (optional) Gateway → the UIs.

Keep Ollama running while Knowledge is up. If Ollama is down, tickets still work and Knowledge keyword search still works; semantic search and Ask do not.

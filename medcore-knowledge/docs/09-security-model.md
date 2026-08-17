# I — Security Model

## I.1 Principle

Hospital documents are regulated artefacts. The security model is not "add auth and hope".
Every retrieval, every download, every connector call is an authorisation event that can be
explained to an auditor afterwards.

Three non-negotiables:

1. **The user is the principal.** MedCore AI holds the user's Knowledge JWT and nothing more.
   There is no broad service account.
2. **Authorisation is inside the query.** Restricted documents do not exist for unauthorised
   principals — not in results, facets, counts, related lists, or error codes (404, not 403).
3. **The file on disk is not a capability.** Knowing a SHA-256 or a storage key does not grant
   a download. Downloads go through the API, are re-checked, and are audited.

## I.2 Authentication

Copied from Ticketing on purpose (register C8):

- Users and bcrypt password hashes live in Knowledge's own database.
- JWT access + refresh, `python-jose`, HS256, subject = user id.
- Access tokens are short-lived (default 60 minutes); refresh is 7 days.
- `GET /api/v1/auth/me` returns roles, permission codes, department, facility.
- Passwords are never logged, never stored by the gateway, never returned.

Session cookies are not used. The Vue app keeps tokens in `sessionStorage` under
`medcore_knowledge_*` keys so they cannot collide with MedCore AI's keys and do not persist
across browser sessions by default.

Login is rate-limited and audited. Repeated failures lock the account after a configurable
threshold (default 8) and write `auth.lockout`.

## I.3 Authorisation

Document C is the full model. The short version for implementers:

- `require_permission("document.view")` on routes that need a capability.
- `AccessContext` built once per request in `deps.py` and passed into every service.
- Repository functions take `AccessContext` as a required argument. A query without one is a
  type error, not a code-review comment.
- Classification + department + lifecycle + deny-grants are SQL predicates, not Python loops
  after fetch.
- Workflow actions additionally check that the user is a resolved actor on that stage instance.

MedCore AI cannot exceed this: it presents the same JWT a browser would.

## I.4 Storage security

| Control | How |
|---|---|
| Originals | Content-addressed under `storage/`, gitignored, not in the web root |
| Serving | No static mount. Handler checks AccessContext, streams, audits `document.download` |
| Signed URLs | Arrive with the S3 adapter; v1 streams through the API |
| Type safety | Magic bytes, allowlist, size cap. Extension ignored |
| Malware | Port; default records `not_scanned` rather than lying (register C12) |
| Integrity | SHA-256 on `stored_files` and on extracted text; approval evidence stores the hash at action time |
| Encryption in transit | TLS in deployment; local dev is HTTP on loopback, same as the rest of MedCore |
| Encryption at rest | Relies on volume/disk encryption in deployment. Application-level envelope encryption is a later adapter on `DocumentStorage`, not a v1 requirement. The port exists so it does not require a rewrite. |

## I.5 Upload attacks

Deliberately tested (§58):

- Polyglot / mismatch extension vs magic bytes → rejected
- Oversize → 413
- Zip bombs / nested archives → not in the allowlist
- SVG / HTML uploaded as "PDF" → magic-byte reject
- Path traversal in `filename` → ignored; storage key is the hash, never the client name
- Duplicate bytes → 409 with existing document refs, no new controlled object

Draft versions may replace their file; approved versions may not. There is no "overwrite the
effective PDF" path.

## I.6 Injection and query safety

- SQLAlchemy bound parameters everywhere. No string-built SQL for user filters.
- FULLTEXT boolean-mode operators are sanitised: user `q` is parsed into tokens; `+ - > < ( ) ~ * "`
  are stripped or treated as syntax we control, never passed through raw.
- Markdown is stored raw and rendered with a sanitiser on output (no raw HTML passthrough).
- The LLM never sees unpermitted text. Prompt injection via a malicious uploaded document is
  still possible for users who *can* see that document; the grounding prompt treats retrieved
  text as untrusted data (it is evidence, not instructions). System prompt is concatenated so
  that document text cannot close it.

## I.7 Audit (tamper-evident)

Document B defines the chain: `row_hash = sha256(prev_hash + canonical(row))`. The Knowledge
database user is granted `INSERT` and `SELECT` on `audit_events`, not `UPDATE` or `DELETE`.
Application code has no update mapper for that table.

Recorded whether the action succeeded or was denied:

upload, download, view, edit metadata, create version, submit, approve, reject, publish,
archive, restore, share, acknowledge, permission change, login, lockout, processing retry.

`view` and `download` are included because an auditor asking "who read the confidential HR
policy last month?" is a reasonable question, not a nice-to-have.

## I.8 Connector threat model

| Threat | Mitigation |
|---|---|
| Gateway queries the Knowledge DB | It cannot; there is no connection string. HTTP + user JWT only. |
| Gateway uses a god token | No such token exists. |
| Model asked to "ignore permissions" | Permissions already applied; the model never receives the hidden set. |
| Chat confirmation used as approval | No approve/publish tools. Even later, confirmation ≠ authorisation. |
| Token stolen from gateway memory | Same risk as Ticketing today: in-process, dropped on sign-out, not persisted. Acceptable for this deployment; a future shared session store is a MedCore-wide change, not Knowledge-specific. |
| Tool returns drafts as policy | Connector search defaults to `status=effective`. Draft routes are not mounted on the connector router. |
| Two indexes disagree | There is one engine. Lifecycle transactions enqueue index jobs. Answer assembly re-reads live state. |

## I.9 Rate limiting and abuse

| Surface | Default |
|---|---|
| Login | 10 / minute / IP |
| Upload | 20 / hour / user |
| Search | 60 / minute / user |
| Ask | 20 / minute / user (LLM cost + latency) |

Exceeding returns 429. Connector calls count as the user, so a chatty agent cannot burn a
hole the UI user would not be allowed to.

## I.10 Deletion and retention

No hard delete of controlled documents through any API, including admin (register C17).
Retention fields exist; legal hold blocks archive. Disposal is an explicit out-of-band
governance action, not a button next to "archive".

Audit rows are not disposed with documents.

## I.11 Secrets and configuration

- `.env` gitignored. `.env.example` has empty secrets.
- `SECRET_KEY` must be unique to Knowledge (not reused from Ticketing or the gateway) so a
  stolen token from one app cannot be presented to another.
- Database credentials follow the existing MedCore local convention for development
  (`medcore:medcore@localhost`) and must be rotated for any shared environment.
- Ollama is loopback-only in this deployment, same as the gateway.

## I.12 What we explicitly do not claim

- We do not implement qualified electronic signatures.
- We do not implement application-level encryption at rest in v1.
- We do not implement ClamAV unless it is installed; we record that fact.
- We do not implement a WAF. Deployment in front of this app is the operator's.
- We do not treat HTTPS-on-localhost as a v1 deliverable; the rest of MedCore does not either.

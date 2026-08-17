# G — Ingestion Pipeline

## G.1 Principle

The browser never waits for OCR, chunking, indexing or embedding (§26). Upload validates,
stores, and returns. Everything after that is a job. If a job fails, the version is
`processing_status = failed` with a reason, and an administrator can retry, replace the file, or
re-index (§54). Nothing fails closed-and-silent.

Governance does not wait on ingestion either. A version can sit in `draft` while processing
runs. It **cannot** be submitted for review while `processing_status = failed`, and it
**cannot** become effective with empty extractable text unless an administrator explicitly
overrides (audited), because an unsearchable "effective" SOP is how knowledge gaps are born.

## G.2 Pipeline

```text
Upload (HTTP)
  │  MIME from magic bytes, never the extension
  │  size cap, allowlist
  │  malware port (ClamAV or "not_scanned")
  │  SHA-256 → duplicate detection
  ▼
Stored (content-addressed bytes) + version row  processing_status = queued
  │
  ▼  (worker)
Text extraction
  │  PDF via PyMuPDF; DOCX via python-docx; Markdown is the body
  │  tables extracted as their own chunks (chunk_kind = table)
  ▼
OCR if necessary
  │  digital text missing or below a character threshold
  │  pytesseract if Tesseract is on PATH
  │  else processing_status = ocr_unavailable (retryable, not silent)
  ▼
Classification assist (optional, never authoritative)
  │  suggest type / department / keywords from text
  │  a human still owns the metadata
  ▼
Chunking
  │  by headings, paragraphs, tables, logical boundaries
  │  every chunk carries document, version, section, page, department,
  │  classification, lifecycle_state, effective_date
  ▼
Keyword indexing
  ▼
Embedding (nomic-embed-text)
  ▼
processing_status = completed
```

Each arrow after "Stored" is a job step. Steps are idempotent: retrying "chunk" deletes that
version's chunks and rewrites them; retrying "embed" rewrites `chunk_embeddings` for those
chunks.

## G.3 Upload validation

| Check | Rule |
|---|---|
| Size | Default 50 MB, configurable. Oversize is `413` with a clear message. |
| Type | Allowlist: `application/pdf`, `application/vnd.openxmlformats-officedocument.wordprocessingml.document`, `text/markdown`, `text/plain`, and images only as OCR sources (`image/png`, `image/jpeg`, `image/tiff`). Extension is ignored. |
| Magic bytes | Must match the allowlist. A `.pdf.exe` is rejected. |
| Malware | `MalwareScanner` port. Default records `scan_status = not_scanned`. ClamAV adapter records `clean` or rejects with `infected` (file not stored). We never claim a file was scanned when it was not (register C12). |
| Duplicate | Same `facility_id + sha256` → the API returns the existing `stored_file` and the documents that already use it: "This file appears to already exist" (§39). The client may still attach it as a *new version of a chosen document*; the API will not silently open a new controlled object. |

Markdown authored in-app skips file validation and lands as `content_source = markdown` with
the body hashed the same way.

## G.4 Storage layout

`DocumentStorage` port (register C4). v1: local filesystem, gitignored.

```text
storage/
  {facility_id}/
    {sha256[0:2]}/
      {sha256[2:4]}/
        {sha256}          original bytes
```

Content-addressed, so two versions that happen to share a file share bytes, and a backup of
`storage/` is verifiable against `stored_files.sha256`. Files are never served as static
assets. Every download goes through an authorised, audited handler. The S3 adapter later issues
short-lived signed URLs from that same handler.

## G.5 Extraction and tables (§28)

- **PDF, digital.** PyMuPDF: page text, heading heuristics (font size / outline), table
  detection where the library returns structured cells. Tables become `chunk_kind = table`
  with a linearised representation (`col1: val1; col2: val2`) *and* a compact JSON of cells so
  we can render them later. Page numbers are preserved.
- **DOCX.** `python-docx`: paragraphs, heading styles (`Heading 1` → section path), tables as
  above. DOCX has no reliable page numbers; `page_from` is null and citations use section.
- **Markdown.** ATX/Setext headings drive `section_path`. Tables (GFM) become table chunks.
- **Images / scanned PDF.** OCR path. Page = image index.

Extraction writes `document_versions.content_hash` (SHA-256 of the concatenated extracted
text). That hash is what approval evidence binds to, and what version comparison short-circuits
on.

## G.6 Chunking (§27)

Rules, in order:

1. Split on heading boundaries first (those become `section_path` / `section_title`).
2. Inside a section, pack paragraphs until ~400 tokens, overlapping the previous chunk by ~60
   tokens so a sentence on a boundary is not lost.
3. A table is never merged into a prose chunk and never split across rows if it fits; oversized
   tables split on row groups with the header row repeated.
4. Empty chunks are dropped. Chunks shorter than a sentence that are not headings are merged
   with the neighbour.

Every chunk row denormalises the governance fields listed in document B, because permission
filtering happens in the same SELECT as candidate selection.

Re-chunking a version is safe: chunks are keyed by `document_version_id` and replaced as a set.

## G.7 Jobs

Database-backed queue (register C6):

```text
jobs
  kind            extract | ocr | chunk | index_keyword | embed | reindex | notify | escalate
  status          queued | running | succeeded | failed | dead
  attempts, max_attempts
  next_run_at
  payload_json    {version_id, …}
  error_text
  locked_by, locked_at
```

Workers claim with `SELECT … FOR UPDATE SKIP LOCKED`. Backoff is exponential. After
`max_attempts` the job is `dead` and the version is `failed` with the last `error_text`.

The version's `processing_status` is a projection of its latest pipeline jobs, shown to
authors and admins:

```text
Queued → Processing (extract) → Processing (ocr) → Indexing → Embedding → Completed
                                                 ↘ Failed: OCR failed
```

Administrators (`processing.manage`) can retry from a named step, replace the file (which
creates a new `stored_file` on the *same* version only while it is still `draft` or
`revision_required`; after approval a new version is required), or force re-index.

## G.8 Lifecycle events also enqueue jobs

Ingestion is not the only producer. Document D's effective-swap transaction enqueues demote /
promote index jobs. Archiving enqueues a job that removes chunks from the default search set
without deleting them (historical view still needs them). Changing classification enqueues a
re-filter (denormalised `classification_id` on chunks). This is how the index cannot quietly
disagree with governance (register C15).

## G.9 Observability (§53)

The admin processing view answers, per version:

- current step
- attempt count and duration
- last error
- whether OCR was skipped, failed, or unused
- whether embeddings exist and for which model
- whether the keyword index contains this version

That is the operational translation of "why is this document not searchable?"

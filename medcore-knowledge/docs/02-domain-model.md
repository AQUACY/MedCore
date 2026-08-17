# B — Domain Model

## B.1 The central distinction

```text
DOCUMENT                          the controlled institutional object
  PHARM-SOP-001                   "Medication Error Management SOP"
  owner, department, type, review policy, classification
        │
        ├── VERSION 1.0  archived
        ├── VERSION 2.0  superseded
        └── VERSION 3.0  EFFECTIVE  ← the authority
                 │
                 ├── FILE   medication-error-management-v3.1.pdf  (sha256, size, mime)
                 ├── APPROVAL EVIDENCE   who approved, which stage, when, comments
                 ├── CHUNKS   section 5.2 / page 8 → text + embedding
                 └── ACKNOWLEDGEMENTS   who has read this version
```

A file is a representation of a version. A version belongs to a document. Uploading a file never
creates a document by itself, and two uploads of the same bytes never silently create two
controlled objects (§39).

## B.2 Entity map

```text
Facility ──< Department ──< User >──< Role >──< Permission
                 │            │
                 │            └──< DocumentAccessGrant >── Document
                 │
                 └──────────────────< Document >─────────────────┐
                                        │                        │
             DocumentType ──────────────┤                        │
             Classification ────────────┤                        │
             RetentionPolicy ───────────┤                        │
             Topic >──< DocumentTopic >─┤                        │
                                        │                        │
                                        ├──< DocumentVersion     │
                                        │        ├──< StoredFile │
                                        │        ├──< Chunk ──< ChunkEmbedding
                                        │        ├──< WorkflowInstance ──< WorkflowStageInstance
                                        │        │                            └──< ApprovalEvidence
                                        │        └──< Acknowledgement
                                        │
                                        ├──< DocumentRelationship >── Document
                                        ├──< ReviewCycle
                                        ├──< DistributionAssignment
                                        └──< AuditEvent

SearchQueryLog ──< SearchResultClick          KnowledgeGap
IngestionJob (generic Job table)              AnswerLog ──< AnswerCitation
```

## B.3 Governance entities

### `documents` — the controlled object

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | Internal only |
| `document_ref` | varchar(64) unique | e.g. `PHARM-SOP-001`; generated from a configurable pattern (§7) |
| `title` | varchar(300) | |
| `subtitle`, `description` | varchar / text | §8 identity block |
| `document_type_id` | FK | Configurable lookup, not an enum |
| `category_id`, `subcategory_id` | FK nullable | |
| `facility_id`, `department_id`, `service_id`, `location_id` | FK | §8 organisation block, §51 |
| `owner_user_id` | FK users | Accountable owner; receives review notices (§15) |
| `author_user_id` | FK users nullable | |
| `classification_id` | FK | Configurable (§34) |
| `sensitivity_level` | smallint | Ordinal, for comparisons |
| `regulatory_category_id` | FK nullable | |
| `lifecycle_state` | varchar(40) | Denormalised from the effective/latest version for fast filtering |
| `current_version_id` | FK versions nullable | The **effective** version; the single source of "what is current" |
| `latest_version_id` | FK versions nullable | May be a draft; never shown to readers |
| `review_period_months` | smallint nullable | Falls back to the type's default |
| `next_review_date` | date nullable | Indexed; drives the review dashboard |
| `retention_policy_id` | FK nullable | |
| `legal_hold` | bool | Blocks archival and disposal |
| `keywords`, `tags`, `synonyms` | text / join tables | §8 search block |
| `is_deleted` | bool | Soft only; no controlled document is ever hard-deleted (register C17) |

`current_version_id` being a single explicit pointer is deliberate: "which version is effective"
is a stored fact, not something derived by sorting version numbers at query time.

### `document_versions`

| Column | Notes |
|---|---|
| `document_id` | FK |
| `version_label` | `3.0`, `3.1` — display form |
| `version_major`, `version_minor` | ints, for correct ordering |
| `lifecycle_state` | `draft`, `in_review`, `revision_required`, `approved`, `published`, `effective`, `under_review`, `superseded`, `archived` (document D) |
| `content_source` | `file` \| `markdown` (register C11) |
| `markdown_body` | longtext, nullable |
| `stored_file_id` | FK, nullable |
| `change_description` | Why this version exists — required on submission |
| `previous_version_id` | Explicit chain, not inferred |
| `supersedes_document_id` | Cross-document supersession (§8) |
| `created_at`, `submitted_at`, `approved_at`, `effective_date`, `superseded_at`, `archived_at` | §8 lifecycle block |
| `next_review_date` | Version-level override |
| `processing_status` | `pending`, `processing`, `completed`, `failed`, `ocr_unavailable` (§54) |
| `processing_error` | Human-readable reason |
| `content_hash` | SHA-256 of the extracted text, for change detection |

Versions are append-only. Metadata corrections are audited; content changes require a new
version. No update path overwrites an approved version's file or body.

### `stored_files`

`sha256` (unique per facility, for duplicate detection §39), `byte_size`, `mime_type` as
*detected from magic bytes* alongside `declared_mime_type`, `storage_key`, `page_count`,
`scan_status` (`clean` / `not_scanned` / `infected`), `uploaded_by`, `uploaded_at`.

### `document_relationships` (§16)

`from_document_id`, `to_document_id`, `relationship_type_id`, `created_by`, `note`. Types are
seeded rows: `related_to`, `supersedes`, `superseded_by`, `implements`, `referenced_by`,
`supporting_document`, `parent_policy`, `child_sop`, `associated_form`, `related_guideline`.
Inverse pairs are declared on the type, so creating one direction materialises the other and the
graph cannot drift. This table is the seed of the future knowledge graph (§10 of the addendum).

### Hierarchy without folders (§17)

`Department`, `DocumentType` and `Topic` are three independent dimensions. `document_topics` is
a join table, so one document belongs to many topics without duplication. There is no folder
tree, and no path column anywhere.

## B.4 Retrieval entities

### `chunks`

`document_version_id`, `ordinal`, `text`, `token_count`, `section_path` (`5.2`),
`section_title`, `page_from`, `page_to`, `chunk_kind` (`prose` / `table` / `heading_block`),
plus denormalised `document_id`, `department_id`, `classification_id`, `lifecycle_state`,
`effective_date`. The denormalised columns exist so permission and metadata filtering happen in
the same SQL pass as candidate selection, rather than as a post-filter (§33 and register C2), and
so every citation can name document, version, section and page (§27).

### `chunk_embeddings`

`chunk_id`, `model` (`nomic-embed-text`), `dim`, `vector` (float32 `BLOB`), `created_at`.
Recording the model means a future model change re-embeds rather than silently mixing vector
spaces.

### Full-text index

MySQL `FULLTEXT` on `chunks.text` and on a materialised `document_search_text` (title, ref,
keywords, tags, synonyms, section headings), behind the `KeywordIndex` port (register C5).

## B.5 Compliance entities

- **`review_cycles`** — per document: due date, state (`scheduled`, `due_soon`, `due`,
  `overdue`, `completed`), assigned reviewer, outcome, completion. A passed review date never
  auto-invalidates a document; escalation behaviour is configuration (§14).
- **`distribution_assignments`** — target by user, department, role, job category or facility
  (§31), with `requires_acknowledgement` and `due_date`.
- **`acknowledgements`** — user, document, **version**, timestamp, source. Keyed on version, so a
  new version can require re-acknowledgement where configured (§30).

## B.6 Audit and telemetry

### `audit_events` (§36)

`actor_user_id`, `actor_role`, `action`, `entity_type`, `entity_id`, `document_id`,
`document_version_id`, `result` (`success` / `denied` / `error`), `context_json`, `ip`,
`user_agent`, `occurred_at`, `prev_hash`, `row_hash`.

Every action in §36 is recorded, including `view` and `download`, and including **denied**
attempts — a denied access on a confidential document is exactly what an auditor wants to see.
`row_hash = sha256(prev_hash + canonical(row))` makes the log tamper-evident: an altered or
deleted row breaks the chain. The table is append-only at the application layer, and the
application's database user is granted no `UPDATE`/`DELETE` on it.

### Analytics (§43, §44)

`search_query_logs` (query text, filters, result count, top score, whether a result was opened,
zero-result flag), `search_result_clicks`, `answer_logs` with `answer_citations` and a grounding
assessment, and `knowledge_gaps` (normalised query cluster, occurrences, best score, status).
"Searches with no useful result" is a first-class recorded metric, not something reconstructed
from logs later.

## B.7 Conventions

Following the existing MedCore backends: integer autoincrement primary keys, plural snake_case
table names, `TimestampMixin` for `created_at`/`updated_at`, string codes plus lookup tables
instead of SQL enums, `Mapped[]` / `mapped_column()` SQLAlchemy 2.0 style, sync sessions via a
`get_db()` generator.

Indexes deserve deliberate attention here, since governance queries are the hot path:
`documents(next_review_date)`, `documents(department_id, lifecycle_state)`,
`documents(document_ref)`, `document_versions(document_id, version_major, version_minor)`,
`chunks(document_version_id, ordinal)`, `chunks(lifecycle_state, classification_id)`,
`acknowledgements(user_id, document_version_id)` unique, `audit_events(document_id,
occurred_at)`, and `stored_files(facility_id, sha256)` unique.

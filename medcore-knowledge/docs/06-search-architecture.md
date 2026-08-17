# F — Search Architecture

## F.1 Principle

There is **one** Knowledge Engine, inside this application. The web UI and MedCore AI both call
it. MedCore AI does not own a second index (register C15). Governance and permissions run
*inside* retrieval, never as a prompt instruction after the fact.

Traditional search must work with Ollama down. Semantic search and Q&A degrade honestly
(document 00, external prerequisites). A user who never touches the ask box can still find the
effective SOP by title, document ID, department, or a phrase inside the file.

## F.2 Pipeline

```text
                 USER QUERY  +  AccessContext  +  filters
                              │
                              ▼
                     Query understanding
                    (exact id?  phrase?  natural language?)
                              │
                 ┌────────────┴────────────┐
                 ▼                         ▼
          Keyword / full-text        Semantic / embeddings
          (MySQL FULLTEXT,           (nomic-embed-text,
           exact document_ref,        cosine over the
           title, tags, headings)     permission-narrowed set)
                 │                         │
                 └────────────┬────────────┘
                              ▼
                         Reranking
                    (authority, recency,
                     exactness, type, dept)
                              │
                              ▼
                    Metadata filters
                 (type, dept, status, topic,
                  owner, dates, classification
                  — applied as SQL, not after)
                              │
                              ▼
                    Permission filter
                 (the C.5 predicate, same
                  statement as candidate select)
                              │
                              ▼
                      Evidence bundle
                 (chunks + document + version
                  + section + page + authority)
                              │
                    ┌─────────┴─────────┐
                    ▼                   ▼
              Ranked results      Grounded answer
              (search UI)         (ask UI / connector)
```

Metadata and permission filtering are drawn *after* the two retrieval legs in the diagram
because that is how the specification presents the idea. In SQL they are applied *during*
candidate selection (denormalised columns on `chunks` — document B). A confidential HR policy
the user may not see is never scored, never counted in a facet, and never handed to the LLM.

## F.3 Query understanding

A cheap, deterministic first pass — not an LLM:

| Signal | Treatment |
|---|---|
| Matches `document_ref` pattern (e.g. `PHARM-SOP-001`) | Exact lookup first. If visible, it is rank 1 regardless of semantic score. |
| Quoted phrase | Phrase search against FULLTEXT boolean mode. |
| Filters only, empty query | Browse: effective documents in scope, sorted by title or recency. |
| Otherwise | Hybrid: keyword + semantic. |

This is why "don't build Vector DB → LLM and call it RAG" is the rule. `PHARM-SOP-001` is an
identifier. Cosine similarity is the wrong tool.

## F.4 Keyword / full-text

Behind the `KeywordIndex` port (register C5). v1 adapter: InnoDB `FULLTEXT`.

Indexed:

- `document_ref`, title, subtitle, description
- keywords, tags, topics, synonyms
- section headings
- chunk text (prose and extracted tables)

Supported operators, mapped onto boolean mode rather than exposed as raw SQL:

- exact (`"medication error"`)
- keyword (tokenised, stopword-aware)
- phrase
- fuzzy (a small application-side edit-distance expansion of tokens longer than 4 chars —
  catches `medicaiton`; not a substitute for semantic search)
- filtered (the faceted dimensions in F.7)

Identifier lookup is a separate equality index, not FULLTEXT, so `PHARM-SOP-001` is found even
when the hyphen would otherwise be tokenised away.

## F.5 Semantic / vector

Behind the `VectorIndex` port (register C3). v1 adapter: float32 BLOBs + process-resident NumPy
matrix, loaded at worker/API start and updated when embedding jobs complete.

- Model: Ollama `nomic-embed-text` (768-d). Model name is stored on each row so a later model
  does not mix spaces.
- Candidate narrowing: metadata + permission predicate first, then cosine over that set. We do
  not scan the whole corpus per query.
- Disabled path: if Ollama is down or the model is missing, the API still returns keyword
  results and sets `semantic_available: false`. The UI shows a quiet notice, not a hard error.

Migration off MySQL is an adapter swap when the triggers in register C3 fire. Re-embedding is
not required to move.

## F.6 Reranking

A transparent weighted sum, logged on the search row so we can tune it. Defaults:

| Signal | Weight | Notes |
|---|---|---|
| Lifecycle authority | 3.0 | `effective` >> `under_review` >> `published` >> `superseded`. Archived is excluded from default search. |
| Exact / strong keyword | 2.0 | Identifier match, title match, phrase match, then body. |
| Semantic similarity | 1.5 | Cosine, only if semantic ran. |
| Current version | 1.5 | `current_version_id` match. Drafts never appear for readers. |
| Department affinity | 0.8 | User's department boosted, not used as a hard filter. |
| Document type affinity | 0.5 | If the query understanding guessed `sop` vs `policy`. |
| Recency of effective_date | 0.3 | Newer effective dates slightly above older, never above authority. |

Superseded and archived documents cannot outrank an effective document on the default tab.
They appear only when the user explicitly enables "include historical" *and* is allowed to see
them.

No cross-encoder in MVP. If ranking quality is the problem, a reranker model is an adapter
behind the same step, not a new pipeline.

## F.7 Faceted search (§19)

Facets are computed from the **permission-filtered** hit set:

- Department
- Document type
- Status (default: Effective)
- Effective date (year / range)
- Review date
- Topic
- Author
- Owner
- Version (usually hidden; useful for historical)
- Classification (only values the user is allowed to see — a reader without
  `document.restricted.view` never sees a Restricted facet count)

Empty query + facets = the browse experience. This is how staff who do not know a title still
walk the library by Pharmacy → SOP → Medication Safety.

## F.8 Evidence bundle

Every retrieval result, whether for the result list or for Q&A, is an evidence object:

```text
document_id          PHARM-SOP-001
title                Medication Error Management SOP
version              3.0
status               effective
effective_date       2026-07-01
department           Pharmacy
classification       internal
score                0.94
source.section       5.2
source.section_title Reporting
source.page          8
source.chunk_id      …
snippet              staff should follow the hospital incident reporting process
authority            current_effective
```

The list UI shows title, id, status, department, snippet. The ask UI and the connector send
this object (trimmed) to the LLM as the *only* factual context it is allowed to use.

## F.9 Grounded answering (§23, §24, addendum)

```text
Evidence bundle
      │
      ▼
Grounding gate
  - at least N chunks (default 1, configurable)
  - all from effective (or explicitly requested historical) versions
  - all passing AccessContext
  - top score above a minimum
      │
      ├─ fail → refuse. "I could not find sufficient authoritative information."
      │         Offer closest visible documents (if any) and "report a knowledge gap".
      │         Never "based on general medical knowledge".
      │
      └─ pass → LLM, with a system prompt that:
                - may only use the supplied evidence
                - must cite document, version, section, page
                - must say when evidence is partial
                - must not invent policy
```

The generated answer and its citations are stored in `answer_logs` / `answer_citations` with
the internal grounding assessment (sections found, source authority, version currency). That
log is how we test that the model did not float free of the evidence (§58, AI grounding tests).

The document remains the authority. The answer is an interpretation with a "View source" link
that opens the viewer at the cited section/page (§29).

## F.10 Related knowledge (§22)

When a document is opened, related items come from two sources, unioned and permission-filtered:

1. Explicit `document_relationships` (always first, labelled by type: parent policy, child SOP,
   associated form…).
2. Semantic neighbours of the current version's centroid, excluding already-linked ids, labelled
   "similar" so staff can tell graph from inference.

MedCore AI gets the same list via `find_related_documents`. The future knowledge graph is this
table plus types; it is not a separate product (document B).

## F.11 Telemetry that search owes the hospital (§43, §44)

Every query writes `search_query_logs`. Zero-result and low-score queries increment a
normalised `knowledge_gaps` cluster. Management sees "127 searches for staff leave procedure,
weak results" — and is expected to write or update a document. The engine never drafts policy.

## F.12 What this is not

- Not filename search.
- Not an LLM with a web-search plugin.
- Not a second index inside MedCore AI.
- Not a system that retrieves first and asks the model to keep secrets.

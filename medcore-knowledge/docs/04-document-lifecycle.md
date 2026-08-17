# D — Document Lifecycle

## D.1 Principle

A document is not a file that happens to have a status field. A document is a controlled object
that occupies exactly one *governance* state at a time, and each of its versions occupies exactly
one *lifecycle* state. Staff never meet a draft as though it were policy. The currently effective
version is a stored pointer (`documents.current_version_id`), not a query-time inference.

States and allowed transitions are **seeded rows** in `lifecycle_states` / `lifecycle_transitions`
(register C10). The graph below is the hospital default. Administrators may add states and
tighten or relax transitions; they cannot delete system states, only deactivate unused ones.

## D.2 Default state machine

```text
                    ┌──────────┐
         create ───▶│  DRAFT   │◀──────────── withdraw
                    └────┬─────┘
                         │ submit
                         ▼
                    ┌──────────┐     reject / request revision
                    │IN REVIEW │──────────────────────────────────┐
                    └────┬─────┘                                  │
                         │ all required stages approved           ▼
                         ▼                              ┌──────────────────┐
                    ┌──────────┐     resubmit           │REVISION REQUIRED │
                    │ APPROVED │◀───────────────────────┴────────┬─────────┘
                    └────┬─────┘                                 │
                         │ publish                               │ abandon
                         ▼                                       ▼
                    ┌──────────┐                            ┌─────────┐
                    │PUBLISHED │                            │ARCHIVED │
                    └────┬─────┘                            └────▲────┘
                         │ effective_date reached                │
                         │ (or immediate, if date = today)       │
                         ▼                                       │
                    ┌──────────┐   new version becomes effective │
                    │EFFECTIVE │─────────────────────────────────┤
                    └────┬─────┘                                 │
                         │ review cycle opened                   │
                         ▼                                       │
                    ┌──────────────┐   no change, review closed  │
                    │ UNDER REVIEW │─────────────────────────────┘
                    └──────┬───────┘         (stays EFFECTIVE)
                           │ replacement version becomes effective
                           ▼
                    ┌────────────┐
                    │ SUPERSEDED │─── archive ──▶ ARCHIVED
                    └────────────┘
```

`REVISED` in the specification is modelled as the *new* version becoming `EFFECTIVE` while the
previous version becomes `SUPERSEDED`. There is no separate `revised` state on the old version —
that would duplicate `superseded` and make "what is current?" ambiguous.

## D.3 State meanings

| State | Who can see it | Authority |
|---|---|---|
| `draft` | Author, owner, users with `document.view_draft` in scope | None. Working copy. |
| `in_review` | Workflow participants, owner, admins | None. Under consideration. |
| `revision_required` | Same as in_review | None. Returned to author. |
| `approved` | Same + users with `document.publish` | Approved but not yet issued. Not citable as policy. |
| `published` | Governance users; optionally announced internally | Issued, waiting to become effective. Not yet the authority unless `effective_date` is today. |
| `effective` | Any user who passes the visibility predicate (document C) | **The authority.** The only state retrieval will cite as current policy. |
| `under_review` | Same visibility as effective for the *content*; owners see the review overlay | Still the authority. A passed review date does **not** remove authority (§14). |
| `superseded` | Users with `document.view_draft` or an explicit historical-view permission; never ranked above effective | Historical. Retrievable when the user asks for a specific old version. Never cited as current. |
| `archived` | Admins, owners, audit. Hidden from default search. | Historical, out of operational use. |

## D.4 One document, two pointers

```text
PHARM-SOP-001
  current_version_id  →  v3.0  EFFECTIVE     ← what staff and AI see
  latest_version_id   →  v4.0  DRAFT         ← what the owner is writing
```

Search, Q&A, related-document cards and the MedCore AI connector all resolve through
`current_version_id`. `latest_version_id` is a convenience for "My work". Confusing the two is
how a hospital accidentally trains staff on a draft.

## D.5 Transition guards

Every transition is a function of `(actor AccessContext, version, definition)`. Failed guards
are audited as `result = "denied"` and return a business error, not a 500.

| From → To | Who | Extra guards |
|---|---|---|
| (create) → draft | `document.create` in the target department | Type, department, classification, owner required |
| draft → in_review | Author or owner, `document.submit` | Change description required; at least one content source (file or markdown); ingestion must not be `failed` |
| in_review → approved | Workflow engine, not a user directly | All *required* stages have `approved` evidence |
| in_review → revision_required | Assigned stage actor, `document.review` | Comment required |
| revision_required → in_review | Author or owner | Starts the workflow instance at the first incomplete required stage (or from the beginning, per definition) |
| approved → published | `document.publish` | Approval evidence complete; file hash recorded |
| published → effective | Scheduler, or publish-with-immediate | `effective_date <= today`; previous effective version of the same document (if any) moves to `superseded` **in the same transaction** |
| effective → under_review | Scheduler when a review cycle opens, or owner starting a revision | Does not change `current_version_id` |
| under_review → effective | Review closed with outcome `no_change` | Review cycle marked completed |
| effective / under_review → superseded | Side-effect of a newer version becoming effective | Previous `current_version_id` swapped; index jobs enqueued |
| any non-archived → archived | `document.archive`, and not on `legal_hold` | Reason required. Effective documents may be archived only if a replacement is already effective, or with an explicit "withdraw with no replacement" admin action that is itself audited. |
| draft / revision_required → archived | Author, owner, or admin | Treated as withdrawn; never was policy |

No transition writes over file bytes, markdown body, or approval evidence. Content change always
produces a new version.

## D.6 Making a version effective (the critical transaction)

This is the operation that must never tear:

```text
BEGIN
  1. Lock the document row.
  2. Assert the incoming version is `published` and its effective_date is due.
  3. If current_version_id is set and different:
        set that version → superseded, superseded_at = now
        enqueue index job: demote its chunks (lifecycle_state = superseded)
  4. Set incoming version → effective, approved_at/effective timestamps.
  5. Set document.current_version_id = incoming.
  6. Set document.lifecycle_state = 'effective' (denormalised).
  7. Recompute next_review_date from review_period_months.
  8. Enqueue index job: promote incoming chunks; drop them from "current" if they
     were indexed speculatively as published.
  9. If the workflow definition says so, open distribution/acknowledgement assignments
     for the new version.
  10. Write audit events for publish, supersede, and pointer change.
COMMIT
```

If step 8's job later fails, the *governance* fact is still correct (the database is the source
of truth — register C15). The document shows `processing_status = failed` on the version and an
administrator can retry. Retrieval re-checks live lifecycle state at answer assembly, so a
stale indexed chunk cannot be cited as current.

## D.7 Review dates do not auto-invalidate

`next_review_date` passing moves the *review cycle* to `overdue` and the version to
`under_review` if so configured. It does **not** clear `current_version_id` and does **not**
stop the document being returned as current policy (§14).

Configurable escalation (scheduler):

| Offset | Default action |
|---|---|
| 90 / 30 / 0 days before | Notify owner and assigned reviewer |
| 1 / 7 / 30 days after | Escalate to department head, then knowledge_admin |
| never | Auto-archive or auto-unpublish — **off** unless an administrator turns it on per type |

The review dashboard counts (`due in 90 / 30 / now / overdue`) are queries against
`review_cycles`, not inferences from `next_review_date` alone, so completed reviews do not keep
appearing as due.

## D.8 Version numbering

- Display label `major.minor` (`3.0`, `3.1`). Stored as two integers so `2.10` sorts after `2.9`.
- Submitting a new version while `current` is `3.0`:
  - editorial / correction → `3.1` (minor)
  - substantive / new approval chain → `4.0` (major)
  - the author chooses; the type can default
- Labels are unique per document. The API rejects colliding labels.
- `previous_version_id` is an explicit FK. History is a chain, not a sort.

## D.9 Version comparison (§10)

Comparison is a retrieval feature, not a storage feature.

1. Both versions must be visible to the actor (historical view permission for superseded).
2. Extracted text (already stored on chunks, ordered by `ordinal`) is diffed at paragraph /
   section granularity.
3. The response is a list of hunks: `added` / `removed` / `modified`, each with
   `section_path`, `page_from`, and both texts.
4. Markdown versions use the same path (the markdown body is the extracted text).
5. Scanned PDFs that never produced text return `comparable: false` with reason
   `ocr_unavailable` rather than an empty "no changes" result.

Identical SHA-256 on the stored files short-circuits to `identical: true` — this is also the
duplicate-upload signal (§39).

## D.10 What staff see vs what governance sees

Staff search, the document viewer default tab, Q&A citations, and MedCore AI all present:

```text
CURRENT EFFECTIVE VERSION: 3.0
Status: Effective    Effective: 2026-07-01    Review: 2027-07-01
Owner: Head of Pharmacy
```

A banner is shown if a newer version exists that the user is allowed to know about
("Version 4.0 is in review") — authors and owners only. Readers are not told that a draft
exists, because that is how rumours start.

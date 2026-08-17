# C — Permission Model

## C.1 Principle

Authorisation is evaluated **inside** the query, before evidence exists. Three rules follow, and
they are the reason this document precedes the search design:

1. Retrieval never returns a document the requester may not see — the LLM is never asked to
   "remember not to mention it."
2. Absence beats denial. An unpermitted document is missing from results, counts, facets and
   related-document lists, and its URL returns `404`, not `403` (§33). A `403` confirms
   existence, which is itself a leak.
3. MedCore AI inherits, never exceeds, the user's own rights (§47). It carries the user's
   Knowledge token; there is no service account with broad read.

## C.2 Roles

Roles grant *capabilities*. They are distinct from workflow stages, which name *approving
authorities* (register C9).

| Role | Purpose |
|---|---|
| `reader` | Find, read, and acknowledge published content. Every staff member. |
| `author` | Everything a reader can do, plus create drafts and new versions for their department. |
| `reviewer` | Perform review-stage actions: comment, request revision, endorse. |
| `approver` | Approve at a stage they are assigned to; publish; set effective dates. |
| `document_owner` | Not a global role — a per-document accountable assignment carrying rights over that document only. |
| `knowledge_admin` | Configure types, classifications, workflows, topics; manage retention; retry failed processing; view all audit. |
| `system_admin` | User and role administration, connector settings. |

## C.3 Permission codes

Enforced with the house `require_permission(...)` dependency factory pattern.

```text
document.view                 read published content within scope
document.view_draft           see unpublished versions
document.create               create a document / new version
document.edit_metadata        change governance metadata
document.submit               submit for review
document.review               review-stage actions
document.approve              approve at an assigned stage
document.publish              publish and set effective
document.archive              archive / supersede
document.own                  owner actions on owned documents
document.relate               manage document relationships
document.download             download original files
document.restricted.view      access `restricted` classification
document.confidential.view    access `confidential` classification
acknowledgement.assign        assign required reading
acknowledgement.view_all      see compliance across the hospital
review.manage                 manage review cycles and escalation
workflow.configure            define approval workflows
taxonomy.configure            types, classifications, topics, relationship types
retention.manage              retention categories, legal hold
audit.view                    read the audit trail
analytics.view                search analytics and knowledge gaps
processing.manage             retry, replace file, re-index
ai.ask                        use grounded Q&A
connector.access              permitted to be reached through MedCore AI
```

## C.4 The access context

Every request resolves one object, passed into every service and every retrieval query:

```python
AccessContext(
    user_id, facility_id, department_id,
    role_codes: set[str],
    permissions: set[str],
    max_classification_level: int,   # from permissions + explicit grants
    department_scope: set[int],      # own + delegated departments
    owned_document_ids: set[int],
    is_admin: bool,
)
```

Retrieval takes `AccessContext` as a required argument. There is no code path that queries
chunks or documents without one — enforced by making the repository functions require it rather
than by convention.

## C.5 The visibility predicate

A document version is visible when **all** hold:

1. **Facility** — same facility, or the user has cross-facility rights.
2. **Lifecycle** — the version is `effective`, or the user holds `document.view_draft` and is in
   the document's department, its workflow, or is its owner. A reader can never see a draft as
   though it were policy (§5).
3. **Classification** — `public` and `internal` need only authentication; `restricted` needs
   `document.restricted.view` **and** department scope, or an explicit grant; `confidential`
   needs `document.confidential.view` **and** an explicit grant.
4. **Explicit deny** — an entry in `document_access_grants` with `deny` overrides any allow.

Expressed as SQL, this becomes a predicate applied in the same statement as candidate selection:

```sql
-- illustrative
WHERE d.facility_id = :facility
  AND (v.lifecycle_state = 'effective' OR :may_view_draft_here)
  AND (c.level <= :max_classification_level OR d.id IN :granted_ids)
  AND d.id NOT IN :denied_ids
```

Facets and counts are computed from the same filtered set, so a facet count can never reveal
how many restricted documents exist.

## C.6 Staged depth (register C2)

**MVP** ships items 1–3 of the predicate plus deny grants: classification, department and
lifecycle gating, applied inside every query, with `404` semantics and audited denials. This is
the security boundary and is not deferred.

**Enterprise** adds per-user and per-document grants with expiry, job-category targeting, and
cross-facility delegation. These extend the same predicate; they do not replace it.

## C.7 Auditing authorisation

Denied attempts are audited with `result = "denied"` and the reason code, while the user sees
only a neutral "not found". Access grant changes are themselves audited events. The compliance
view can therefore answer "who tried to reach this confidential policy, and were they allowed?"

## C.8 Connector-specific rules (§47)

The connector surface is read-oriented. MedCore AI may search, read metadata and permitted
content, list related documents, and retrieve review or acknowledgement information the user is
entitled to. It may not publish, approve, change an effective version, alter permissions or
delete. Any future write capability follows the gateway's existing pending-action confirmation
pattern *and* is re-authorised here on its own merits — a confirmation in chat is not an
authorisation.

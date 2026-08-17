# E — Approval Workflow Engine

## E.1 Principle

Roles grant *capabilities*. Workflows name *approving authorities*. They are not the same
thing (register C9). Adding "Clinical Governance" as a stage must not require inventing a new
application role.

An approval is never a boolean. It is an immutable evidence row: who, in which role, at which
stage, on which version, at what time, with what action and comment (§12). The engine records
evidence; it does not "set approved = true".

Digital signatures are not implemented (register C13). The evidence row is the seam they bind
to later: identity, timestamp, version, document hash, stage.

## E.2 Definitions are data

```text
workflow_definitions
  name, description, is_active, is_system
  match: document_type_id?, department_id?, classification_id?,
         governance_level?, facility_id?
  on_reject: return_to_author | return_to_stage
  on_resubmit: restart | continue_from_rejected_stage
  parallel_policy: all_must_approve | any_may_approve   (per stage, overridable)

workflow_stages
  definition_id, position, name, required
  assignment_rule: role | department_role | named_user | document_owner | document_author
  assignment_value: e.g. role code `approver`, or `department_head`, or user id
  mode: sequential | parallel
  sla_hours, escalate_to_stage_id?
  can_delegate: bool
```

### Matching

When a version is submitted, the engine picks the **most specific** active definition:

```text
type + department + classification
  > type + department
  > type + classification
  > type
  > department
  > default (is_system, no match filters)
```

A document type of `sop` in Pharmacy with classification `internal` therefore does not
accidentally inherit the Medical Director chain used for `clinical_guideline` + `restricted`.

Administrators can preview "which workflow would this document use?" before submitting.

## E.3 Instances

Submitting a version creates:

- one `workflow_instances` row (`version_id`, `definition_id`, `status = in_progress`)
- one `workflow_stage_instances` row per stage (`pending` for the first sequential stage,
  `blocked` for later sequential stages, `pending` for every member of a parallel group)

A stage instance is completable only when it is `pending`. Completing a required sequential
stage unblocks the next. Completing all required members of a parallel group unblocks the next
sequential stage.

When every required stage is `approved`, the engine transitions the *version* from `in_review`
to `approved` (document D). The engine never publishes. Publishing is a separate capability.

## E.4 Assignment resolution at runtime

| Rule | Resolves to |
|---|---|
| `document_owner` | `documents.owner_user_id` |
| `document_author` | `document_versions.created_by` (or `author_user_id`) |
| `role` | Active users holding that role in the document's facility |
| `department_role` | Users holding that role **and** belonging to the document's department (e.g. "department head of Pharmacy") |
| `named_user` | The specific user id stored on the stage |

If resolution yields zero people, the instance is marked `blocked_unassigned` and the
knowledge_admin is notified. A workflow must not silently skip a required stage because the
hospital has a vacancy.

Multiple resolved users on a sequential stage: any one of them may act (the others are
informed). On a parallel stage: each resolved user is a member; `all_must_approve` vs
`any_may_approve` is the stage's `parallel_policy`.

## E.5 Actions a stage actor may take

| Action | Evidence | Effect |
|---|---|---|
| `approve` | Required. Comment optional. | Stage instance → `approved`. |
| `reject` | Comment **required**. | Per definition: version → `revision_required`, or return to a named earlier stage. Remaining stages stay on the instance for history. |
| `request_revision` | Comment required. Same evidence shape as reject; milder intent. | Version → `revision_required`. |
| `comment` | Comment required. | No state change. Visible on the timeline. |
| `delegate` | Target user + comment. Only if `can_delegate`. | Stage actor becomes the delegate; original actor recorded as `delegated_by`. Delegate cannot re-delegate unless the definition allows it. |
| `escalate` | Automatic when `sla_hours` elapses, or manual. | Notify `escalate_to`; original actor remains able to act. |

Every action inserts one `approval_evidence` row and one `audit_events` row. Evidence rows are
append-only. A later reject does not delete an earlier approve; the timeline is the record.

## E.6 Approval evidence (§12)

```text
approval_evidence
  version_id
  stage_instance_id
  actor_user_id
  actor_role_at_time          snapshotted, because people change jobs
  action                      approve | reject | request_revision | comment | delegate | escalate
  comment
  version_label               snapshotted
  document_hash               SHA-256 of the stored file or markdown body at the moment of action
  occurred_at
```

The snapshot of role and hash is the reason this is evidence rather than a log. If the file is
replaced after an approval (it shouldn't be — versions are append-only — but ingestion retries
exist), a hash mismatch on the evidence row is a visible integrity warning, not a silent pass.

Example the UI and the API both render:

```text
Medication Safety SOP v3.0

Department Head     Approved    12 Aug 2026 14:02    "Fits current formulary."
Quality Assurance   Approved    13 Aug 2026 09:17
Medical Director    Approved    14 Aug 2026 16:44
```

## E.7 Seeded default workflows

Two definitions ship so the hospital is not staring at an empty configuration screen.

**Default — departmental (most SOPs, procedures, forms)**

```text
Author (submit)
  → Department Head        department_role = department_head
  → Approved
```

**Default — governed (policies, clinical guidelines, restricted)**

```text
Author (submit)
  → Department Head        department_role = department_head
  → Quality Assurance      role = reviewer, department = QA (or hospital QA role)
  → Final Approver         role = approver
  → Approved
```

The specification's longer chain (Department Head → QA → Clinical Governance → Medical Director)
is expressible by adding stages to a copy of the governed definition. It is not hard-coded,
because not every hospital has a Clinical Governance office on day one.

## E.8 Conditional and parallel (engine capability, staged delivery)

The engine data model supports, from the first migration:

- sequential stages
- parallel groups
- reject / revision / resubmit / delegate / escalate
- conditional skip via `required = false` plus a `condition_json` (e.g. skip QA when
  classification is `public`)

**MVP** ships sequential + reject/revision/resubmit + evidence. Parallel, delegation, SLA
escalation and `condition_json` are enabled in the Enterprise phase (document J) on the same
tables. This avoids a second workflow product later.

## E.9 What MedCore AI may not do

The connector has no `approve`, `publish`, `reject`, or `delegate` tools (§47). A chat
confirmation in MedCore AI is not an authorisation here. If a write capability is ever added, it
must:

1. Appear in the gateway's `WRITE_TOOLS` set and use the existing pending-action confirmation.
2. Be re-authorised inside Knowledge against `AccessContext` and the workflow instance.
3. Produce the same evidence row a UI click would produce.

Until then, the connector is read-only with respect to governance.

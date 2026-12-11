# Mission validation workflow — design note

## State machine

```text
draft ──submit──▶ submitted ──approve(L1)──▶ approved ──start──▶ in_progress
  │                  │                          │                    │
  │                  ├──reject──▶ rejected      ├──cancel──▶ cancelled
  │                  └──cancel──▶ cancelled     └──resubmit──▶ submitted
  └──cancel──▶ cancelled

approved ──resubmit──▶ submitted   (cost edits allowed again; approval invalidated)
in_progress ──submit_report──▶ report_submitted ──settle──▶ settled
```

`settled` and `cancelled` are terminal. `rejected` has one exit, `resubmit`,
which is also allowed from `approved` so cost estimates can be corrected after
approval (rule 9). A resubmission clears the prior justification, approval and
advance before re-running validation, so stale approval data cannot authorize a
new over-cap submission.

## Data model changes

- `Mission.status` keeps its name but its choices become the eight workflow
  states above. `status` becomes read-only on the generic update endpoint.
- `Mission` gains `submitted_at`, `approved_at`, `settled_at`, and the
  over-cap justification fields (`per_diem_justification`,
  `per_diem_justification_by`, `per_diem_justified_at`).
- New per-company `CompanyMissionSettings` (one-to-one): approval levels
  (1 or 2), strict segregation flag, advance cap %, receipt threshold,
  default/supported currencies, budget policy, designated approvers and
  finance users. When no row exists, safe placeholder defaults are applied:
  `approval_levels=1`, `strict_segregation=False`, `advance_cap_percent=80.00`,
  `receipt_threshold=50000.00`, `default_currency='xof'`, `budget_policy='off'`.
  The 80% and receipt-threshold values are placeholders to confirm with the
  business owner; they are configurable per company and never hardcoded in
  validation code.
- New `PerDiemScale` (company + zone + daily rate + currency).
- New append-only `MissionHistory` (actor, timestamp, from/to state, action,
  optional comment).
- New `MissionAdvance` (one per mission), `MissionExpense` (type, amount,
  date, currency, `File` receipt, justification/approval) and immutable
  `MissionSettlement` (signed amount, direction, snapshot).

## Decisions where the spec was ambiguous

1. **Legacy data** — `planned → draft`, `in_progress → in_progress`,
   `completed → settled` (with a zero-amount legacy settlement snapshot),
   `cancelled → cancelled`. A data migration performs the mapping.
2. **Over-cap per diem** — a requester cannot self-justify. An approver must
   first call `justify_cap`; only then can `submit` pass the cap rule. The
   justification actor and timestamp are stored.
3. **"Justified" expenses** — finance marks an expense justified and records
   `approved_amount` (≤ the claimed amount). Settlement sums approved amounts,
   capped further by the per-diem scale for `per_diem` lines.
4. **Overlapping missions** — active states are `submitted`, `approved`,
   `in_progress` and `report_submitted`; overlap is checked per member on
   submission and on resubmission.
5. **Two-level approval** — the second `approve` (from `approved`) must be a
   different user from level 1 and must satisfy the finance permission, which
   implements the specified "manager then finance" chain. Until level 2 is
   complete, `start`, `record_advance` and `settle` are rejected with
   `approval_incomplete`. Level 1 notifies the finance approver rather than
   the requester/leader.
6. **Strict segregation** — when `strict_segregation=True`, the finance actor
   recording an advance or settling must be distinct from **every** approver
   in the chain, including the level-2 finance approver. This resolves the
   literal reading of "finance must not be the same person as the approver":
   in a two-level company, a third finance user is needed for settlement.
   With strict mode off, the legacy admin/superadmin fallback remains.
7. **Superadmin** — keeps the existing global read visibility, but gets no new
   silent write bypass: approval/finance checks still require an admin,
   designated approver or finance user of the mission's company. The requester
   can never approve their own mission, even as superadmin.
8. **Budget rule (rule 3)** — the existing `Project` model has **no budget or
   remaining-budget field**. I did not invent one. `budget_policy` is stored
   and exposed for future use, but no budget validation is performed. This is
   the one specified rule that cannot be enforced against the current schema.
9. **Structured errors** — validation failures return DRF field-keyed errors
   with a machine-readable `code` per field, e.g.
   `{"cost_per_diem": [{"detail": "...", "code": "per_diem_cap_exceeded"}]}`.
10. **Event payloads** — `EventOutbox.payload` is a plain `JSONField`, so
   settlement amounts are emitted as decimal strings in the event while the
   stored `MissionSettlement.amount` remains a `DecimalField`.

## Events, audit and notifications

New event types are added to `EventTypes`: `mission.submitted`,
`mission.approved`, `mission.rejected`, `mission.resubmitted`,
`mission.started`, `mission.cancelled`, `mission.report_submitted`,
`mission.advance_recorded`, `mission.expense_justified`, `mission.settled`.

Each transition emits exactly one outbox row inside the same transaction as
the state change. The existing audit consumer stores any event type without a
whitelist, so it needs **no code change** beyond the new constants.

New notification types notify approvers on submit, the requester/leader on
approve/reject/resubmit, and finance on report submission. In two-level mode,
the first approval notifies the finance approver instead. Designated
approvers/finance users who are not mission members are included in the scoped
mission queryset so they can act through the API without cross-company access.

## UI and immutability notes

The frontend calls `/missions/{id}/available-actions/` so buttons mirror the
server's role, state, approval-chain and segregation checks; the server remains
authoritative. Resubmission exposes inline cost editing because cost changes
are only permitted through that action. Structured rule errors are rendered
inline from both the workflow component and the mission detail forms.

Any authenticated user with a company may create a mission and choose team
members and a mission chief. The user picker endpoint (`/users/`) is read-only
for non-admins and scoped to their company. Mission serializer querysets are
likewise scoped to active, approved users of that company for both
`member_ids` and `leader_id`, including for superadmins editing a mission.
Workflow rule codes always drive translated UI text; backend French detail
strings are never shown directly when a matching i18n rule exists.

Company administration is exposed in the sidebar to superadmins and company
admins. Superadmins keep full company CRUD at `/admin/companies`. Company
admins see a "Company" menu at `/company` and may only read and edit their own
company's name, slug and description; billing/status fields and
create/delete remain superadmin-only and are enforced server-side.

Both roles also get "Mission settings" at `/admin/mission-settings` to choose
the company's supported currencies and default currency. The default currency
is auto-included in the supported list and stored first; the model's
`currencies()` and the serializer both enforce that ordering. The
`/mission-settings/currency-choices/` endpoint returns only supported codes
with the default first, and the mission form applies a defensive client-side
sort so the default is always the first option. Superadmins may target another
company with `?company_id=`; company admins are always scoped to their own
company. Expense/advance currency follows the mission currency, so there is no
second picker to keep in sync.

`MissionHistory` and `MissionSettlement` reject updates and deletes at the
model layer (`save`/`delete` raise), in addition to the read-only API endpoints.
All monetary calculations use `Decimal`; transport costs are converted with
`Decimal(str(value))` before storage.

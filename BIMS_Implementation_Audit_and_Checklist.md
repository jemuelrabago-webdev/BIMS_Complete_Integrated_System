# BIMS Integrated System — Requirements-to-Code Audit
**Baseline reviewed:** `BIMS_Complete_Integrated_System.zip`
**Purpose:** Establish a transparent implementation checklist before the next code changes.
**Status:** Source-level review only; not a production security certification.

## 1. Current implementation found in the source

| Area | Evidence in current project | Assessment |
|---|---|---|
| Django foundation | `manage.py`, settings, URL configuration, requirements, templates | Present |
| Resident registry | Resident model, search, create/edit, activate/deactivate views | Partial; lifecycle and household linkage need completion |
| Certificate requests | Status transitions and serial number generation | Partial; fee collection/receipt linkage, printable template, public verification need verification/completion |
| Incidents | Incident model, create/list, limited visibility filtering | Partial; assignment/update/close workflow and role scoping need more work |
| Finance | Draft/post/reconcile/void logic and maker-checker check | Partial; ledger, receipt, budget, reports, and audit consistency need verification |
| Barangay cases | Case model, list/create | Partial; hearing, mediation, settlement, referral and closure workflows incomplete |
| Households | Household model, list/create | Partial; resident membership/linkage and household lifecycle need completion |
| Health profiles | Restricted HealthProfile model and role check | Partial; update workflow, access audit, retention, and finer permissions need review |
| Assets | Asset model and create/list | Partial; assignment, maintenance, movement, and disposal workflows incomplete |
| Announcements | Published public announcements and staff create/list | Partial; edit/archive and publication controls need completion |
| Public incident tickets | Public submission, reference number, staff status transitions and audit events | Partial; rate limiting, spam controls, privacy handling and safe public status lookup need completion |
| Audit logs | View-level audit helper and audit page | Partial; coverage, tamper resistance, actor/IP handling, and duplicate/missing events need review |
| Archives | Snapshot with HMAC for eligible inactive residents | Partial; restoration, retention policy, key management, and approved disposal are not complete |
| Cloud synchronization | `SyncOutbox` model and status screen | Scaffolding only; no configured cloud transport or conflict resolver |
| User roles | Seven role groups created by management command; views use group names | Partial; permissions matrix and per-role dashboards need explicit verification |
| UI | Shared base, sidebar/navigation, module templates, login and public portal | Present but requires consistent visual and mobile usability review |
| Database | Core migrations included; SQLite development setup and PostgreSQL dependency/configuration | Partial; production database and migration procedure need verification |
| Deployment/security | `.env.example` and settings | Not deployment-ready until HTTPS, secrets, host configuration, backup/restore, logging, and operational checks are validated |

## 2. Implementation order and acceptance checklist

### Phase A — Secure foundation and role dashboards
- [ ] Map each role to allowed modules, list, create, update, transition, export, and admin actions.
- [ ] Verify that dashboard counts and recent audit activity do not leak confidential information to low-privilege roles.
- [ ] Provide role-specific landing dashboards and navigation.
- [ ] Test unauthenticated, authenticated-but-unprivileged, authorized, and superuser cases.
- [ ] Review direct URL access and POST-only state-changing actions.

**Acceptance:** Automated tests prove each role can access only its approved functions and cannot bypass restrictions by entering URLs directly.

### Phase B — Resident and household lifecycle
- [ ] Registration and duplicate checks.
- [ ] Verification/activation with recorded actor and timestamp.
- [ ] Household-to-resident relationship and household head handling.
- [ ] Edit, deactivate, archive, restore, and controlled permanent-disposal workflow.
- [ ] Search, filters, pagination, and export permissions.

**Acceptance:** Every lifecycle transition is authorized, audited, reversible where policy permits, and covered by tests.

### Phase C — Certificates and public services
- [ ] Request intake, review, approval, rejection, cancellation, issuance.
- [ ] Link fees and receipts to financial records rather than treating certificate fee fields as proof of payment.
- [ ] Printable certificate with controlled serial number and authorized signatory fields.
- [ ] Public verification page reveals only minimal non-sensitive information.
- [ ] Test all invalid state transitions and role restrictions.

**Acceptance:** No certificate can be issued before approval; serials are unique; all transitions are audited.

### Phase D — Finance and treasury
- [ ] Transaction draft, independent approval, posting, reconciliation, void/correction policy.
- [ ] Collection receipts and disbursement vouchers.
- [ ] Budget, ledger, running balances, monthly/annual reports.
- [ ] Enforce decimal validation, non-negative amounts where applicable, and required references.
- [ ] Prevent direct admin bypass of financial workflow.
- [ ] Test concurrency and audit every state change.

**Acceptance:** Maker-checker is enforced; posted/reconciled records cannot be silently edited or erased; reports reconcile to source entries.

### Phase E — Cases, incidents, BHW and assets
- [ ] Incident assignment, status changes, referral, resolution and closure.
- [ ] Confidential case records, hearing calendar, mediation outcome and referral.
- [ ] BHW health profiles and program activity with strict role-scoped access.
- [ ] Asset assignment, movement, repair, stock adjustment and disposal.
- [ ] Audit access to sensitive health/case records.

**Acceptance:** Each module has end-to-end tested workflows and least-privilege access.

### Phase F — Reports, archives, public portal and UI
- [ ] Consistent responsive design and accessible navigation.
- [ ] Search, filtering, pagination, empty states, validation feedback.
- [ ] Printable certificate, receipts, vouchers, case records, and reports.
- [ ] CSV/PDF exports with role checks and privacy-aware field selection.
- [ ] Public portal spam/rate controls, safe request tracking and announcements.
- [ ] Archive integrity verification, restoration, retention schedule, and approved disposal.

**Acceptance:** UI works on desktop/mobile; reports are traceable to database records; public endpoints resist abuse.

### Phase G — Deployment readiness
- [ ] PostgreSQL configuration and clean migration on a fresh database.
- [ ] Production secret management, `DEBUG=False`, `ALLOWED_HOSTS`, secure cookies, HTTPS.
- [ ] Static/media handling, WSGI/ASGI server, reverse proxy and firewall guidance.
- [ ] Encrypted backups, restore drill, retention and incident response.
- [ ] LAN availability and synchronization design tested; no sync claim until transport/conflict resolution exists.
- [ ] Privacy impact review, data minimization, access review, and staff training.
- [ ] Run full automated tests and manual role-based acceptance testing.

**Acceptance:** Fresh install and restore are repeatable; no known critical/high security defects remain; authorized LGU reviewers sign off.

## 3. Important technical findings to address early

1. Dashboard metric queries and recent audit activity are scoped by role in the current view and template. Keep this behavior covered as dashboard cards evolve.
2. Group checks are hard-coded in views; a documented role-permission matrix and tests are needed to prevent inconsistencies.
3. `SyncOutbox` is only a local foundation. There is no actual cloud endpoint, retry protocol, idempotency contract, or conflict resolver.
4. Archive HMAC signing is an integrity check, not encryption. Secret/key management and verification/restore workflows are needed.
5. A certificate's `fee_amount` is not proof that payment was collected; certificate and treasury records need a deliberate linkage.
6. The public ticket endpoint needs abuse controls and careful handling of reporter personal data.
7. A running development server and passing unit tests do not establish production readiness.

## 4. Delivery policy

- Keep one canonical project and version-controlled changes; avoid unrelated replacement ZIPs.
- Create backups before schema changes.
- Make each change in a coherent batch with tests and a short change log.
- Do not import real resident, health, case, or financial data until deployment and security controls are reviewed.
- Call the system “production-ready” only after all deployment acceptance criteria are met and the responsible organization approves it.

## Change log
- 2026-11-08: Added role-authorized, POST-only public ticket status transitions with state validation, handler tracking, and audit events. Confirmed dashboard metrics and audit activity are role-scoped in the current implementation. Django system check passed; automated tests were not run.
- 2026-11-08: Added a Treasury year-end readiness checklist, blocks for incomplete periods and unresolved items, live-total checks before approval, draft refresh with audit logging, and treasury entry locks for approved years.
- 2026-11-08: Added a maker-checker reopening request for approved treasury closings, revision snapshots, downstream-year safeguards, and an audited route to return the close to draft for later reconciliation.

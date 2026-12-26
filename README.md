# LINDONGAN — Barangay Information Management System (BIMS)

A Django-based barangay information management system developed for organizing resident records, barangay services, certificates, incidents, treasury workflows, and administrative records.

> **Project status:** Integrated development build. This repository documents the implemented application modules and current limitations. It is not certified for production or official government use.

## Project showcase

The LINDONGAN login interface is the selected visual preview for this project. The screenshot will be added to the repository under `docs/screenshots/lindongan-login.png` so it can be displayed here once the image is uploaded.

## Technology stack

- **Backend:** Python, Django
- **Database:** SQLite for development; PostgreSQL configuration supported
- **Frontend:** HTML, CSS, JavaScript, Bootstrap (where used in the application)
- **Tools and deployment workflow:** Git, GitHub, environment-based configuration

## Main modules

- Resident registry and household records
- Certificate request and issuance workflow
- Barangay ID request, approval, issuance, and QR verification
- Blotter, incidents, and barangay case records
- Treasury workflows with maker-checker approval
- Restricted health profiles for authorized BHW users
- Asset inventory and public announcements
- Public ticket intake, audit events, and records/archive foundations

---

## Usability update in this package

Certificate requests are paginated 25 at a time. Search, certificate type, and status filters stay selected while moving between pages, and the list reports the current page and total matching requests. Older requests are no longer hidden behind a fixed 300-row display limit. Resident search already supports filters and pagination, and dashboard cards are shown according to the signed-in user's access.

Shared record lists now show 25 results per page with keyword search, module-specific status or area filters, and a matching-record count. This includes households, restricted health profiles, assets, announcements, public incident tickets, and the sync outbox.

This package is an integrated Django development baseline based on `BIMS_System_Documentation.pdf` and the user's Release 03/04 code. It provides working application modules, role-gated views, resident intake and soft deactivation, certificate lifecycle, Barangay ID request and issuance workflow, incident logs, barangay cases, treasury maker-checker workflow, household registry, restricted BHW health profiles, asset inventory, public announcements/ticket intake, audit events, archive snapshots with HMAC integrity tags, and a sync outbox data model.

**Important truth-in-labeling:** this is an integrated development build, not a certified production system. TLS termination, real cloud sync/conflict resolution, legally approved retention schedules, encrypted cold-storage implementation, backup/restore automation, security assessment, privacy impact assessment, and government legal/records compliance validation remain deployment work. HMAC integrity tags are not encryption. Do not put real sensitive data into a public or unreviewed deployment.

## Windows / VS Code setup

Use a new folder and preserve the earlier project as a backup.

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py setup_bims_roles
python manage.py check
python manage.py test core --verbosity 2
python manage.py runserver
```

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal and activate again. Both core migrations are included. Apply them with `migrate`; do not delete or regenerate migrations unless model changes are made later.

Open `http://127.0.0.1:8000/`. Public announcements and ticket intake are at `/portal/`. Staff accounts should be assigned to the exact Django groups below.

## Roles and suggested access

Create these Django groups in `/admin/auth/group/`:
- `System Administrator` — infrastructure, account lifecycle, archive/sync oversight
- `Punong Barangay` — executive dashboard, independent approval of treasury and Barangay ID requests, meeting-minutes review, and high-level reports
- `Barangay Secretary` — resident records, certificates, Barangay ID request review and issuance, announcements, and records workflows
- `Barangay Treasurer` — finance entry and asset inventory; posting requires a different approver
- `Barangay Tanod` — incidents and field reports
- `Lupon Personnel` — barangay case workflows
- `BHW` — resident demographic view and restricted health profiles

A superuser bypasses application group checks; do not use a superuser account for routine work. These group checks are application-level guardrails and must be complemented by reviewed admin permissions and object/field-level privacy controls before production.

## Certificate print layouts

Residency, indigency, and clearance certificates use type-specific print wording and purpose panels while sharing the saved barangay header, seal, serial number, signature blocks, and print-preview behavior. Indigency issuance requires the Secretary to record a short internal assessment basis; that note is retained for audit and is not printed on the certificate.

## Barangay ID issuance

Approved resident accounts linked to an active, verified resident record can request a new ID, renewal, or replacement through **My Barangay IDs**. The Barangay Secretary checks and prepares the request; the Punong Barangay or an authorized System Administrator makes the independent approval decision; an authorized Secretary issues the card. The preparer cannot approve the same request, and the approver cannot issue that same card. Requests and decisions create notifications and audit entries.

ID numbers are assigned at issuance. Renewal or replacement supersedes the resident's prior current ID while retaining its history. An expiry date is optional because the barangay must set its own policy; BIMS does not assign a fee. The printable card uses the saved barangay seal and office header and opens the browser print preview in the current tab. The current card template does not include a resident photo because the registry does not yet store resident photos.

The printed ID now includes a QR code that opens a public verification page. The page reports whether the ID is current, expired, revoked, or replaced, and displays only the name and ID number needed to match the card. A QR printed while running on `127.0.0.1` points back to that local machine; use a reachable network address or deployed domain for phone-based scanning.

## Walk-in resident service requests

The Walk-in Service Desk lets an authorized Secretary search the resident registry and submit certificate or Barangay ID requests at the counter. It reuses the certificate and ID review queues, records the intake channel, and does not require a resident portal account. If no record exists, staff can register the person and the request together; the new resident is saved as pending verification and the Secretary is taken to the Resident Registry to verify and activate that record. Pending resident requests cannot be reviewed or issued until the record is active. Certificate fees and official receipts continue through the Treasurer's existing approval flow and paid collections are posted to Treasury; the current Barangay ID process has no fee configured.

## Database / PostgreSQL

SQLite is the default development database. For PostgreSQL, set `DATABASE_URL=postgresql://user:password@host:5432/database` and install requirements. Configure `PGSSLMODE=require`/server-side TLS according to your environment; the sample defaults to `prefer` and is not a substitute for deployment review. Set `DJANGO_SECRET_KEY` and `BIMS_ARCHIVE_HMAC_KEY` to independently generated secret values. Never commit `.env` or real credentials.

## Fiscal-year rollover

The active fiscal year can only be switched to a year with an official opening balance. FY2026 is the configured initial ₱0.00 baseline. Later years must have an opening balance carried forward from the previous year's approved treasury closing. Preview a rollover before saving it:

```powershell
python manage.py initialize_fiscal_year --year 2027 --dry-run
```

After the previous year's closing is approved and the preview is correct, initialize the new year:

```powershell
python manage.py initialize_fiscal_year --year 2027
```

The command creates or verifies the opening balance and activates the year. Do not activate a later year until its preceding closing has been approved. Active-year changes made through the top-bar selector are audited.

The Treasury page shows a year-end readiness checklist for period completion, opening balance, draft transactions, pending cash verification, and existing closing records. An approved closing locks that year's treasury entries and transitions. If figures change while a closing is still a draft, refresh the draft and have the independent approver review the updated totals.

To validate the next-year handoff before year-end without retaining any test records, run this local SQLite simulation:

```powershell
python manage.py simulate_fiscal_year_transition
```

It temporarily creates an example approved closing and matching next-year opening balance inside a database transaction, validates activation, and rolls both records back. It does not change the active year or any existing business records.

An approved closing can be reopened only through a reasoned request from an authorized treasury user and approval by a different authorized officer. Reopening is blocked if later-year openings or treasury records already exist. The prior approved totals and approver details are preserved as a revision snapshot; after the year is complete and reconciled, refresh the reopened draft and submit it for independent approval.

## Lifecycle and records

Residents use PENDING, ACTIVE, INACTIVE and ARCHIVED states; deactivation is a soft status change. Archive action snapshots inactive records older than 365 days and adds an HMAC integrity tag. No permanent disposal action is implemented because the barangay must approve retention schedules, legal holds, authorization, and disposal policy before such a destructive feature is built. The archive HMAC secret must be backed up separately and rotated under documented procedure.

## Offline / cloud synchronization

`SyncOutbox` is a foundation for queued sync events. No cloud endpoint, transport protocol, timestamp conflict resolver, retry worker, or cloud database is connected in this package. Do not describe it as completed offline/cloud sync.

## Security and legal caveats

The requirements document references RA 7160 and RA 10173. This code is not a legal compliance certification. Before real use, perform a Data Privacy Act assessment, lawful-basis/notice and retention review, incident response and access review, penetration testing, encrypted backup and restore drills, HTTPS/TLS deployment, monitoring, and approval by responsible LGU officials/legal counsel.
# Monthly meeting minutes

Barangay Secretaries can prepare regular monthly or special meeting minutes from **Monthly Meetings** in the staff menu. A draft can be sent to the Punong Barangay for review; the reviewer can finalize it or return it with a correction note. Finalized minutes are read-only in the application. Attendance, agenda discussions, decisions, follow-up owners, print layout, and saved text revision history are kept with the meeting record.

AI revision is optional and disabled by default. To enable it, configure an OpenAI-compatible chat-completions service in the application environment (or in the project `.env` file):

```text
MINUTES_AI_API_URL=https://your-approved-provider.example/v1/chat/completions
MINUTES_AI_API_KEY=your-provider-key
MINUTES_AI_MODEL=your-provider-model
```

The API key may be left blank for a local service that does not require authentication. Restart Django after changing these settings. The application sends only the selected text section after the user clicks **Revise with AI**. The suggestion is shown beside the original and is not saved unless the user accepts it and saves the meeting. Use a provider approved for the barangay’s meeting information; a private/local provider can keep the text on the local network.

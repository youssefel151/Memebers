# Orionex privacy and publication operations

## Release privacy checklist

- [ ] **Data and purpose.** Record identity and contact data for member accounts, applications and guest entry, attendance and RSVPs for event operations, messages and tasks for collaboration, publication preferences and permissions, uploaded documents for the library, and audit and abuse-prevention records. Verify required fields and who can access each category.
- [ ] **Retention and deletion.** Name the person responsible for privacy requests and identity verification. Approve retention by category, holds, account and related-record removal or de-identification, and a verified removal procedure. Test it with a synthetic account. Include exports, photos, the private Blob store, resolved requests, and provider logs. The existing retention command covers only the categories described below.
- [ ] **Backups and private storage.** Record backup expiry and restore access. Ensure private files still require authorization after a restore, and define how approved deletions are applied after restoring historical data. Review encrypted backups of the database and object storage.
- [ ] **Processors and regions.** Record Vercel hosting and Blob, Neon PostgreSQL or the actual database provider, mail delivery, and browser/CDN requests for fonts, scanner assets and any embedded media. Verify configured processing and backup regions, access, contracts, and redaction and retention across providers.
- [ ] **Historical exposure.** Restrict repository access. Assess the previously committed database, workbook and archives and any clones or exports. With the operator, rotate any potentially exposed signing keys, database, Blob and mail credentials, review imported user credentials, and invalidate sessions or bearer URLs as required. Treat any history cleanup and incident notification as separately approved work.
- [ ] **Formalities and sign-off.** Confirm the responsible operator, published contact and notices, applicable CNDP filing or authorization and foreign transfers, purpose and retention approvals, and incident handling with the operator and counsel. Record the decision before public release. Preview uses synthetic data. [CNDP website guidance](https://www.cndp.ma/conformite-des-sites-web/) · [CNDP formalities](https://www.cndp.ma/formalites/)

## Publishing the legal pages

Orionex operates from Morocco. Set `ORIONEX_OPERATOR_NAME` to the legal name of the person or organization responsible for the site and `ORIONEX_PRIVACY_EMAIL` to a mailbox that someone checks. Identify the actual mail delivery provider in `ORIONEX_MAIL_PROVIDER`. Enter `ORIONEX_CNDP_REFERENCE` after the relevant CNDP filing or authorization has a reference. Read through the privacy and terms texts with the operator before publishing them. Update the corresponding version in `core/privacy.py` whenever the approved text changes in a material way and keep a copy of each version.

Review the CNDP notification, cookie and international-transfer requirements for the actual processing and vendor regions. The production app uses Vercel for hosting and private Blob storage, Neon PostgreSQL, and the configured email provider. Inventory their recipients and locations and confirm the agreements that cover the account and its plan. Google Fonts, the QR scanner CDN, and external media hosts can receive browser requests. The app's embedded visitor analytics script was removed. Check the deployment dashboard and other integrations for any separately enabled telemetry. [CNDP website guidance](https://www.cndp.ma/conformite-des-sites-web/) [Vercel Data Processing Addendum](https://vercel.com/legal/dpa) [Neon product-specific terms](https://neon.com/platform-terms)

## Privacy requests and publication permissions

- Assign someone to review **Privacy requests** in Django Admin and the privacy mailbox on business days. Use the appropriate response deadline for your obligations. Verify the requester's identity before disclosing or deleting records. Review other people's information, required retention and holds. Respond securely and record the outcome, then close the request. The public form creates a private queue item.
- Use the partner and gallery fields in Django Admin to record permission references. References can be ticket numbers, licence names or dates of written approvals. Keep supporting documents in restricted storage. Existing partner logos and gallery items require an evidence entry before public display. Check photos for permission from the rights holder and from people pictured where required. Review video captions and transcripts before publishing video.
- Members can opt in or withdraw their public listing in **Settings**. Public team listings and project showcase names use this choice. Staff can hide a listing independently. Existing accounts start with no recorded public opt-in.
- The repository's public visibility was confirmed through the unauthenticated GitHub API. Available Git history still contains the former database and member workbook. Restrict repository access, assess who could have accessed or cloned the data, and review possible notification obligations with the operator or Moroccan privacy counsel. Git index removal leaves prior commits and external copies available to their holders.

## Retention

Approve retention by record type and document exceptions, including any legal holds. The application supports configured age limits for rejected applications, past event guests, past event attendance and RSVPs, and member messages. Rejected applications without a recorded decision date are excluded pending individual review. The command reports only counts in dry-run mode.

1. Populate the applicable `ORIONEX_RETENTION_*_DAYS` environment variables with approved values.
2. Run `python manage.py purge_expired_records` on the intended database and verify the counts and any holds. Where a category contains records on hold, keep its purge disabled or resolve the hold workflow first.
3. After approval and a recovery check, use `python manage.py purge_expired_records --apply`. Schedule it only after the procedure works with the club's retention and hold requirements.

Review log retention in the hosting and mail services. Review snapshot and backup expiry in the database and object-storage services. Include saved spreadsheets, admin exports, resolved privacy requests and shared backup copies in the operator's schedule. The Django cleanup command only covers the listed application records.

## ORIONEX Live

Anonymous submissions store question text, a session reference, a random
submission key for safe retries, and workflow timestamps and states. The
question table has no attendee account, contact details, raw IP address, or
browser identifier. Attendees can still type identifying information into a
question. Keep moderation enabled for events where questions need to be
reviewed before publication.

The submission form uses Django's CSRF cookie and a signed random browser cookie
scoped to that session's form. The browser cookie and signed form expire after
24 hours. The fallback form uses a signed two-minute confirmation cookie
containing the public session identifier and whether approval is needed.
The latest submission's private status uses a signed, HttpOnly cookie scoped
to that session's receipt endpoint. It expires after two hours and contains
the session identifier and question identifier. The endpoint returns only the
current status. Draft text stays in page memory. Abuse counters store keyed digests scoped to the session and based on
the browser value, client network, or session. The existing
`clearratelimits` command removes expired counters. These digests are
pseudonymous operational data.

The module's application log records submission storage failures without the
question body, browser token, or raw IP. Existing Django security logging may
record the route pattern and status. Hosting, proxy, and log-drain services can
retain source IPs, request paths containing public session identifiers, and
timestamps. Review their actual collection, access, and retention settings
before public use. The moderation audit records staff identities and actions
without copying attendee text.

Approve the retention period and any holds before enabling the module for a public
event. Turning off public visibility removes questions from the live feed while
preserving the private queue. To review the application records for an explicitly
closed and hidden session, use `python manage.py purge_live_qa_session SESSION_ID`.
The command reports counts only. After verifying the intended database, session
and hold status, use `--apply` to remove the session, its questions, assignments
and audit entries. This command does not change backups, vendor logs, or the
separate expired-counter cleanup process.

## Asset and dependency licence review

| Material | Evidence and handling |
| --- | --- |
| DM Sans and Manrope | Google Fonts upstream supplies both under SIL Open Font License 1.1. Preserve the licence and copyright notices if you package or self-host the fonts. [DM Sans licence](https://github.com/google/fonts/blob/main/ofl/dmsans/OFL.txt) [Manrope licence](https://github.com/google/fonts/blob/main/ofl/manrope/OFL.txt) |
| html5-qrcode 2.3.8 | The scanner uses the pinned CDN build with integrity verification. Upstream identifies it as Apache 2.0. Retain the upstream licence, copyright and any applicable NOTICE if you redistribute it. [Project licence](https://github.com/mebjas/html5-qrcode/blob/master/LICENSE) [Release](https://github.com/mebjas/html5-qrcode/releases/tag/v2.3.8) |
| Installed Python packages | Local package metadata identifies Django and dj-database-url as BSD-3-Clause, Gunicorn, WhiteNoise and Vercel Blob as MIT, and Psycopg packages as LGPL-3.0-only. Openpyxl is listed as MIT, and Pillow as MIT-CMU. Check the bundled notices of each resolved package and dependency before distribution. Pay particular attention to LGPL components, binary packages, bundled dependencies, and packages whose metadata does not identify their exact licence conclusively. |
| Orionex logo, icons and background | The files exist in the repository. Confirm creator, ownership or usable licence before publishing. The repository files alone do not establish rights. |
| Gallery media and partner logos | Review per asset and record permission in Django Admin before public display. New exhibition captions or alternative text do not establish publication rights. |

Apply Django migration `core.0023` before promoting the application changes. Confirm the privacy and terms links, a form submission with both required choices, an admin queue item, the profile opt-in, and retention dry-run counts in staging.

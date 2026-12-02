# Orionex privacy and publication operations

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

## Asset and dependency licence review

| Material | Evidence and handling |
| --- | --- |
| DM Sans and Manrope | Google Fonts upstream supplies both under SIL Open Font License 1.1. Preserve the licence and copyright notices if you package or self-host the fonts. [DM Sans licence](https://github.com/google/fonts/blob/main/ofl/dmsans/OFL.txt) [Manrope licence](https://github.com/google/fonts/blob/main/ofl/manrope/OFL.txt) |
| html5-qrcode 2.3.8 | The scanner uses the pinned CDN build with integrity verification. Upstream identifies it as Apache 2.0. Retain the upstream licence, copyright and any applicable NOTICE if you redistribute it. [Project licence](https://github.com/mebjas/html5-qrcode/blob/master/LICENSE) [Release](https://github.com/mebjas/html5-qrcode/releases/tag/v2.3.8) |
| Installed Python packages | Local package metadata identifies Django and dj-database-url as BSD-3-Clause, Gunicorn, WhiteNoise and Vercel Blob as MIT, and Psycopg packages as LGPL-3.0-only. Openpyxl is listed as MIT, and Pillow as MIT-CMU. Check the bundled notices of each resolved package and dependency before distribution. Pay particular attention to LGPL components, binary packages, bundled dependencies, and packages whose metadata does not identify their exact licence conclusively. |
| Orionex logo, icons and background | The files exist in the repository. Confirm creator, ownership or usable licence before publishing. The repository files alone do not establish rights. |
| Gallery media and partner logos | Review per asset and record permission in Django Admin before public display. New exhibition captions or alternative text do not establish publication rights. |

Apply Django migration `core.0023` before promoting the application changes. Confirm the privacy and terms links, a form submission with both required choices, an admin queue item, the profile opt-in, and retention dry-run counts in staging.

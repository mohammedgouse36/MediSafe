# Member 4 — Advanced Features (MediSafe)

This folder is a complete working copy of the Django backend supplied for this task, with Member 4 features integrated into the existing `medicines` app. It is not a standalone second Django application.

## Included features

1. Expiry email reminders at 30, 15, 7 and 1 days.
2. Duplicate prevention using a unique `NotificationLog` record for medicine + expiry date + reminder interval.
3. Disposal workflow with quantity tracking and persistent history.
4. Analytics page and JSON endpoint, including monthly disposed-quantity chart.
5. Optional OCR upload, editable review form, and explicit user confirmation before saving a medicine.

## Important source limitation

The supplied `MediSafe-main.zip` contained only a README. The implementation is therefore based on the separate uploaded `MediSafe-feature-django-backend.zip`. Before merging into the team's actual current repository, compare its latest `medicines/models.py`, migrations and settings. Do not overwrite newer teammate changes blindly.

## Run in VS Code (Windows)

1. Extract this ZIP.
2. Open the extracted `Member4-Advanced-Features` folder in VS Code.
3. Open Terminal → New Terminal.
4. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

5. Install dependencies:

   ```powershell
   python -m pip install -r requirements-member4.txt
   ```

6. Apply migrations and run checks:

   ```powershell
   python manage.py makemigrations --check --dry-run
   python manage.py migrate
   python manage.py check
   python manage.py test medicines
   ```

7. Start the site:

   ```powershell
   python manage.py runserver
   ```

8. Register/login and use the Dashboard, Disposal, Analytics and Scan medicine links.

## Email reminders

Local default uses Django's console email backend. Run:

```powershell
python manage.py send_expiry_reminders
```

Email text appears in the terminal. The command must be scheduled once daily in production (for example, Windows Task Scheduler or cron). It is not automatically scheduled by Django.

For real SMTP delivery, set environment variables before running the server/command:

- `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`
- `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`
- `EMAIL_USE_TLS=True`
- `DEFAULT_FROM_EMAIL`

Use an app password or provider-approved credential; never commit secrets.

## OCR setup

OCR is optional. Install the Python dependencies from `requirements-member4.txt`, and install the Tesseract OCR application separately on Windows. Ensure the Tesseract executable is on PATH. If OCR is unavailable, the page reports the dependency issue; manual medicine entry remains available.

OCR output is a suggestion only. The user must edit/review and submit the confirmation form before a Medicine row is created. Expiry date parsing supports common printed date forms, but must be checked against the package.

## Disposal safety

The app supplies general guidance only. It does not claim a verified local collection point. Users are directed to a pharmacist or local health/waste authority for product- and location-specific instructions. The app does not advise flushing or household drain disposal.

## Analytics definitions

- Total medicines: all Medicine records owned by the logged-in user.
- Active medicines: records not fully disposed.
- Expiring medicines: active records expiring today through the next 30 days.
- Expired medicines: active records with an expiry date before today.
- Medicines disposed: disposal log entries (one entry per recorded disposal action).
- Quantity disposed: sum of quantities in disposal log entries.
- Monthly trend: quantity disposed grouped by disposal-record month.

## GitHub branch workflow in VS Code

This extracted folder has no Git history by design. To push as a branch, clone the GitHub repository first, then copy the changed files into that clone (or extract this project as your working copy and initialise/attach Git only if you understand the repository history).

Recommended safe approach:

1. In VS Code, clone `https://github.com/mohammedgouse36/MediSafe.git` into a separate folder.
2. Create branch `feature/member-4-advanced-features`.
3. Copy the Member 4 changed files/folders from this ZIP into the matching paths in that clone. Preserve any newer team changes.
4. Review Source Control changes; do not commit `db.sqlite3`, `.venv`, secrets or local media.
5. Commit and push the branch.

Example commands in the cloned repository terminal:

```bash
git checkout -b feature/member-4-advanced-features
git status
git add medicines medisafe/settings.py requirements-member4.txt MEMBER4-GUIDE.md
git commit -m "Add Member 4 advanced medicine management features"
git push -u origin feature/member-4-advanced-features
```

Do not push directly to `main`.

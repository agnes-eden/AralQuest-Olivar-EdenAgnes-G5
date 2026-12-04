# AralQuest

AralQuest is a Django learning application for Grade 3–4 students and teachers in the Philippines. Teachers publish story-based quests containing one or more multiple-choice questions. Students submit their answers for teacher review without immediate correct-or-wrong feedback.

## Current features

- Student registration, login, logout, and profile management
- Separate student and teacher dashboards with role-based access
- Teacher-managed class rosters with live student search suggestions, add, and remove actions
- Published quests visible only to students assigned to the quest's teacher
- Teacher-created Reading, Language, or Math quests with multiple story-question sets and optional pictures
- Quest create, read, update, and delete screens for the teacher who created each quest
- Student quest browsing, answering, retries, and personal progress view
- Student progress and teacher results views showing saved quest submissions and per-question responses
- Teacher activity overview listing students who submitted answers to the teacher's quests
- Friendly 404 and 500 error pages that do not expose technical details
- PostgreSQL persistence through Django models and migrations

### Progress-tracking scope

Each quest submission stores one response per story-question set, including retries. Students can review when they submitted a quest without seeing correctness feedback. Teachers can review correctness per question and see a simple cross-quest activity summary. Competency/remediation analytics and offline/PWA functionality are not included yet.

## User flows

### Student

1. Register an account; new registrations are assigned the Student role.
2. Log in and set Grade 3 or Grade 4 in **My profile**.
3. Be added to a teacher's class roster.
4. Open **Explore quests** and choose a published quest from that teacher for your grade.
5. Answer each story question and submit the quest. Review submission history in **My progress**; correctness is available to the teacher for review.

### Teacher

1. Register an account, then have an administrator assign its profile the Teacher role.
2. Log in and add registered students to your class from **Manage my students**.
3. Open **Manage learning quests** from the teacher dashboard.
4. Create and publish a quest with a subject, grade, and one or more story sets. Each set has a story, optional picture, question, four distinct choices, and a correct answer.
5. Edit or delete that quest, open **View results** to review answers from your current students, or open **View student activity** to see activity across your quests.

Teachers can only manage their own quests and roster. A student can belong to one teacher's class at a time and can only play that teacher's published quests; if the student has a grade set, only quests for that grade are shown. Removing a student revokes access to the teacher's quests but preserves historical submissions. Correctness is stored for teacher review and is not shown to students after submission.

## Requirements

- Python compatible with Django 6.1
- PostgreSQL
- pip

## Setup on Windows

Run these commands from the repository root in PowerShell.

1. Create a virtual environment and install dependencies:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

2. Create a PostgreSQL database and a `.env` file in the repository root:

   ```dotenv
   SECRET_KEY=replace-with-a-long-random-secret
   DEBUG=True
   ALLOWED_HOSTS=localhost,127.0.0.1
   DB_NAME=aralquest
   DB_USER=postgres
   DB_PASSWORD=your-local-database-password
   DB_HOST=localhost
   DB_PORT=5432
   DB_SSLMODE=disable
   ```

   `SECRET_KEY` is required, and `DEBUG` defaults to `False` if omitted. `ALLOWED_HOSTS` is a comma-separated list; keep it limited to hosts you serve. `DB_SSLMODE=disable` is suitable for a local PostgreSQL server. For a hosted database, use the SSL mode required by the provider. Keep `.env` private; do not commit credentials.

3. Apply migrations and start the development server:

   ```powershell
   python manage.py migrate
   python manage.py runserver
   ```

4. Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/).

If PowerShell activation is unavailable, use the virtual environment's interpreter directly:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

## Deploying on Render

The `render.yaml` Blueprint configures a free web service to deploy from `main`. It installs dependencies, collects static files, applies migrations at startup, and runs Django with Gunicorn. Create the Blueprint from the public GitHub repository after the deployment changes have been merged into `main`.

When Render prompts for environment values, provide:

- `ALLOWED_HOSTS`: the Render hostname only, such as `your-service.onrender.com`
- `CSRF_TRUSTED_ORIGINS`: the HTTPS origin, such as `https://your-service.onrender.com`
- `DB_NAME`, `DB_USER`, `DB_PASSWORD`, and `DB_HOST`: values from the hosted PostgreSQL provider

Render generates `SECRET_KEY`; the Blueprint sets `DEBUG=False`, `DB_PORT=5432`, and `DB_SSLMODE=require`. Keep database credentials in Render's environment settings, never in the repository. After deployment, add the live deployment link and test accounts (test passwords only) here.

## Assigning the Teacher role

Public registration creates student accounts. To assign a teacher role:

1. Create an administrator account:

   ```powershell
   python manage.py createsuperuser
   ```

2. Visit [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/) and sign in.
3. Open **Accounts → User profiles**, edit the profile for the intended teacher account, and set **Role** to **Teacher**.
4. Sign in with that teacher account and choose **Manage learning quests** from the teacher dashboard.

Registration creates a profile for each new account. Edit that existing profile rather than trying to add a duplicate.

## Validation

Quest fields are required and restricted to the supported subjects, grades, and answer labels. Answer choices must be distinct; repeating a choice displays **“Each answer choice must be different.”** on the quest form. The correct result is calculated on the server when a student submits an answer.

To see this validation in the UI, log in as a teacher, open **Create a quest**, enter the same text in two answer-choice fields, and submit. The quest is not saved until the choices are different.

## Tests

With the test database configured and accessible, run:

```powershell
python manage.py test
```

## Production note

The included settings are intended for development. Before deployment, configure a private `SECRET_KEY`, set `DEBUG=False`, restrict `ALLOWED_HOSTS`, and configure database SSL appropriately.

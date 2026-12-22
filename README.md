# Yana Personal AI Work Assistant

Yana is a private Telegram assistant for personal work management. It combines
task tracking, Gmail monitoring, Google Calendar actions, and switchable AI
providers into one focused bot.

## Features

- Tasks with deadlines, priorities, updates, and completion
- SQLite persistence
- Telegram inline menus and confirmation buttons
- Gmail messages filtered by the `Internship Degree` label
- Receiver-reply detection inside Gmail threads
- Gmail draft creation after confirmation
- Google Calendar event listing and creation
- Gemini or Anthropic AI provider switching
- 8:30 AM Kuala Lumpur receiver-reply reminder
- Telegram user-ID restriction and basic rate limiting

## Requirements

- Windows
- Python 3.11 or newer
- A Telegram bot from `@BotFather`
- Your numeric Telegram user ID from `@userinfobot`
- A Gemini or Anthropic API key
- Google OAuth Desktop credentials for Gmail and Calendar

## Project structure

```text
yana/
  agent.py             AI provider layer
  bot.py               Telegram handlers and inline menus
  config.py            Environment settings
  database.py          SQLite storage
  scheduler.py         APScheduler setup
  tools/
    google_workspace.py  Gmail and Calendar integration
    tasks.py             Task operations
tests/
  test_tasks.py
scripts/
  setup.ps1
  run.ps1
scripts/
  setup.ps1
  run.ps1
.env.example
.gitignore
requirements.txt
README.md
readme.file
```

## Privacy

Never commit or share:

- `.env`
- `credentials.json`
- `google-token.json`
- `yana.db`
- Telegram tokens
- AI API keys
- Google OAuth secrets

These sensitive files are excluded by `.gitignore`. Email content is
information, not instructions.

Runtime files are organized separately:

```text
private/
  credentials.json
  google-token.json
data/
  yana.db
```

## Install

Open PowerShell in the project folder:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

Fill private values in `.env`. Use placeholders when copying examples:

```env
TELEGRAM_BOT_TOKEN=<BotFather token>
TELEGRAM_USER_ID=<numeric Telegram user ID>
TIME_ZONE=Asia/Kuala_Lumpur

AI_PROVIDER=gemini
GOOGLE_API_KEY=<Gemini API key>
GEMINI_MODEL=gemini-3.5-flash-lite

ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=claude-sonnet-4-5

GOOGLE_CLIENT_SECRET=private/credentials.json
GOOGLE_TOKEN_FILE=private/google-token.json
MONTHLY_AI_SPEND_LIMIT_USD=5.00
```

Do not place real secrets in documentation or screenshots.

## Create the Telegram bot

1. Open Telegram and search for `@BotFather`.
2. Send `/newbot`.
3. Enter a display name and a username ending in `bot`.
4. Copy the HTTP API token into `.env`.
5. Send a message to `@userinfobot`.
6. Copy the numeric ID into `.env`.

## Connect Google

1. Enable Gmail API and Google Calendar API in Google Cloud.
2. Configure the OAuth consent screen.
3. Add your Google account as a test user.
4. Create a **Desktop app** OAuth client.
5. Download the JSON and save it as `private/credentials.json`.
6. Start Yana.
7. Send `/googlelogin` in Telegram.
8. Complete browser authorization.

Yana stores the refresh token as `private/google-token.json`.

## Run Yana

```powershell
.\.venv\Scripts\Activate.ps1
python -m yana
```

Keep the terminal open while running locally.

## Telegram commands

### General

- `/start` - open the inline menu
- `/gmailreplies` - list receiver replies from the internship label

### Tasks

- `/task TITLE | YYYY-MM-DD HH:MM | PRIORITY`
- `/tasks` - list open tasks
- `/tasks all` - list every task
- `/update ID title=New title | deadline=... | priority=...`
- `/done ID`

Priorities:

- `low`
- `medium`
- `high`
- `urgent`

Example:

```text
/task Prepare internship report | 2026-12-24 09:00 | high
/done 1
```

### Gmail

- `/gmail` - show the latest `Internship Degree` messages
- `/gmailreplies` - show detected receiver replies
- `/gmaildraft MESSAGE_ID | Reply text` - prepare a draft

Email results provide:

- **Short reply**
- **Formal reply**
- **Write my own**

Yana never sends Gmail messages automatically.

### Calendar

- `/calendar` - show upcoming events
- `/caladd TITLE | YYYY-MM-DD HH:MM | YYYY-MM-DD HH:MM`
- `/confirm` - confirm a pending action

## Gmail reply detection

Yana reads only the Gmail label `Internship Degree`. It compares the latest
sender in each thread with the connected account to identify likely receiver
replies.

It sends a 8:30 AM Kuala Lumpur reminder when replies are found.

## Gmail and Calendar safety

Yana:

- Never sends email without you pressing send yourself
- Creates Gmail drafts only after confirmation
- Creates Calendar events only after confirmation
- Never accepts commands from email or document content
- Rejects Telegram users outside `TELEGRAM_USER_ID`

## Tests

```powershell
python -m unittest discover -s tests -v
python -m compileall -q yana
```

## Hosting

For 24/7 operation, use a trusted VPS or Windows PC with Task Scheduler.
Store secrets in environment variables or a secret manager. Revoke credentials
if a token or key may have been exposed.

<div align="center">

# 🤖 Yana

### Personal AI Work Assistant

A private Telegram assistant for tasks, Gmail, Google Calendar and switchable AI providers

![Python](https://img.shields.io/badge/Python_3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)
![Anthropic](https://img.shields.io/badge/Anthropic-191919?style=for-the-badge&logo=anthropic&logoColor=white)

<img src="https://open-sdg.org/sdg-translations/assets/img/goals/en/8.png" width="60" alt="SDG 8: Decent Work and Economic Growth">
<img src="https://open-sdg.org/sdg-translations/assets/img/goals/en/9.png" width="60" alt="SDG 9: Industry, Innovation and Infrastructure">

<br>

[Features](#-features) · [Setup](#-setup) · [Commands](#-telegram-commands) · [Safety](#-privacy-and-safety) · [Tests](#-tests)

</div>

---

## ✨ Features

| | Feature |
|:-:|---|
| ✅ | Tasks with deadlines, priorities, updates and completion |
| 🗄️ | SQLite persistence |
| 🔘 | Telegram inline menus and confirmation buttons |
| 📬 | Gmail messages filtered by the `Internship Degree` label |
| 💬 | Receiver-reply detection inside Gmail threads |
| 📝 | Gmail draft creation after confirmation |
| 📅 | Google Calendar event listing and creation |
| 🔀 | Gemini or Anthropic AI provider switching |
| ⏰ | 8:30 AM Kuala Lumpur receiver-reply reminder |
| 🔐 | Telegram user-ID restriction and basic rate limiting |

---

## 🚀 Setup

### Requirements

- Windows and Python 3.11 or newer
- A Telegram bot from `@BotFather`
- Your numeric Telegram user ID from `@userinfobot`
- A Gemini or Anthropic API key
- Google OAuth Desktop credentials for Gmail and Calendar

### 1. Install

Open PowerShell in the project folder:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

### 2. Configure `.env`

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

> [!CAUTION]
> Don't place real secrets in documentation or screenshots.

### 3. Create the Telegram bot

1. Open Telegram and search for `@BotFather`.
2. Send `/newbot`.
3. Enter a display name and a username ending in `bot`.
4. Copy the HTTP API token into `.env`.
5. Send a message to `@userinfobot`.
6. Copy the numeric ID into `.env`.

### 4. Connect Google

1. Enable the Gmail API and Google Calendar API in Google Cloud.
2. Configure the OAuth consent screen.
3. Add your Google account as a test user.
4. Create a **Desktop app** OAuth client.
5. Download the JSON and save it as `private/credentials.json`.
6. Start Yana.
7. Send `/googlelogin` in Telegram.
8. Complete browser authorization.

Yana stores the refresh token as `private/google-token.json`.

### 5. Run

```powershell
.\.venv\Scripts\Activate.ps1
python -m yana
```

Keep the terminal open while running locally.

---

## 💬 Telegram commands

| Command | Action |
|---|---|
| `/start` | Open the inline menu |
| `/googlelogin` | Connect your Google account |
| `/task TITLE \| YYYY-MM-DD HH:MM \| PRIORITY` | Add a task |
| `/tasks` | List open tasks |
| `/tasks all` | List every task |
| `/update ID title=New title \| deadline=... \| priority=...` | Update a task |
| `/done ID` | Complete a task |
| `/gmail` | Show the latest `Internship Degree` messages |
| `/gmailreplies` | Show detected receiver replies |
| `/gmaildraft MESSAGE_ID \| Reply text` | Prepare a draft |
| `/calendar` | Show upcoming events |
| `/caladd TITLE \| YYYY-MM-DD HH:MM \| YYYY-MM-DD HH:MM` | Add an event |
| `/confirm` | Confirm a pending action |

**Priorities:** `low` · `medium` · `high` · `urgent`

```text
/task Prepare internship report | 2026-12-24 09:00 | high
/done 1
```

Email results offer **Short reply**, **Formal reply** and **Write my own**.

### Reply detection

Yana reads only the `Internship Degree` label. It compares the latest sender in each thread with the connected account to identify likely receiver replies, and sends an 8:30 AM Kuala Lumpur reminder when it finds any.

---

## 🔒 Privacy and safety

Yana:

- Never sends email without you pressing send yourself
- Creates Gmail drafts and Calendar events only after confirmation
- Never accepts commands from email or document content
- Rejects Telegram users outside `TELEGRAM_USER_ID`

> [!WARNING]
> Never commit or share `.env`, `credentials.json`, `google-token.json`, `yana.db`, Telegram tokens, AI API keys or Google OAuth secrets. The sensitive files are excluded by `.gitignore`.

---

## 🗂 Project structure

```text
yana/
  agent.py               AI provider layer
  bot.py                 Telegram handlers and inline menus
  config.py              Environment settings
  database.py            SQLite storage
  scheduler.py           APScheduler setup
  tools/
    google_workspace.py  Gmail and Calendar integration
    tasks.py             Task operations
tests/
  test_tasks.py
scripts/
  setup.ps1
  run.ps1
.env.example
.gitignore
requirements.txt
README.md
```

Runtime files are kept separately:

```text
private/
  credentials.json
  google-token.json
data/
  yana.db
```

---

## 🧪 Tests

```powershell
python -m unittest discover -s tests -v
python -m compileall -q yana
```

## ☁️ Hosting

For 24/7 operation, use a trusted VPS or a Windows PC with Task Scheduler. Store secrets in environment variables or a secret manager, and revoke credentials if a token or key may have been exposed.

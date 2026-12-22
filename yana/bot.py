import asyncio
import logging
import re
import time
from collections import deque
from datetime import datetime
from typing import Deque
from zoneinfo import ZoneInfo

from apscheduler.triggers.cron import CronTrigger

from telegram import Update
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from yana.agent import AIProvider
from yana.config import load_settings
from yana.database import Database
from yana.scheduler import create_scheduler
from yana.tools.google_workspace import GoogleWorkspace
from yana.tools.tasks import complete_task, create_task, list_tasks, update_task


logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("yana")
logging.getLogger("httpx").setLevel(logging.WARNING)


class RateLimiter:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.calls: dict[int, Deque[float]] = {}

    def allow(self, user_id: int) -> bool:
        now = time.monotonic()
        window = self.calls.setdefault(user_id, deque())
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= self.limit:
            return False
        window.append(now)
        return True


def parse_deadline(text: str) -> str | None:
    match = re.search(r"(\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2})?)", text)
    if not match:
        return None
    raw = match.group(1).replace("T", " ")
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return parsed.isoformat(timespec="minutes")


def format_task(task: dict) -> str:
    deadline = f" | deadline {task['deadline']}" if task["deadline"] else ""
    return f"#{task['id']} [{task['priority'].upper()}] {task['title']}{deadline}"


def main() -> None:
    settings = load_settings()
    logging.getLogger().setLevel(settings.log_level)
    logger.info("Starting Yana")

    database = Database(settings.database_path)
    scheduler = create_scheduler(settings.time_zone)
    provider_key = (
        settings.google_api_key
        if settings.ai_provider in {"gemini", "google"}
        else settings.anthropic_api_key
    )
    provider_model = (
        settings.gemini_model
        if settings.ai_provider in {"gemini", "google"}
        else settings.anthropic_model
    )
    ai = AIProvider(settings.ai_provider, provider_key, provider_model)
    limiter = RateLimiter(settings.rate_limit_per_minute)
    google_workspace = GoogleWorkspace(
        settings.google_client_secret,
        settings.google_token_file,
        settings.time_zone,
    )
    pending_external_actions: dict[int, dict] = {}
    waiting_for_reply: dict[int, str] = {}
    gmail_message_ids: dict[str, str] = {}

    application = Application.builder().token(settings.telegram_bot_token).build()

    async def authorized(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
        user = update.effective_user
        if user is None or user.id != settings.telegram_user_id:
            if update.effective_message:
                await update.effective_message.reply_text("Sorry, Yana is private.")
            logger.warning("Rejected Telegram user %s", user.id if user else "unknown")
            return False
        if not limiter.allow(user.id):
            await update.effective_message.reply_text(
                "A little too fast! Please wait one minute and try again."
            )
            return False
        return True

    async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await authorized(update, context):
            return
        keyboard = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("📧 Gmail", callback_data="menu:gmail"),
                    InlineKeyboardButton("📅 Calendar", callback_data="menu:calendar"),
                ],
                [
                    InlineKeyboardButton("✅ My tasks", callback_data="menu:tasks"),
                    InlineKeyboardButton("➕ Add task", callback_data="menu:addtask"),
                ],
            ]
        )
        await update.effective_message.reply_text(
            "Hi Adryiana! I'm Yana, your work assistant. 😊\n"
            "What would you like to do?",
            reply_markup=keyboard,
        )

    async def task_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await authorized(update, context):
            return
        raw = " ".join(context.args).strip()
        if not raw:
            await update.effective_message.reply_text(
                "Usage: /task TITLE | YYYY-MM-DD [HH:MM] | PRIORITY"
            )
            return

        parts = [part.strip() for part in raw.split("|")]
        title = parts[0]
        deadline = parse_deadline(parts[1]) if len(parts) > 1 else None
        priority = parts[2].lower() if len(parts) > 2 else "medium"
        if len(parts) > 1 and not deadline:
            await update.effective_message.reply_text(
                "I couldn't read that deadline. Use YYYY-MM-DD or YYYY-MM-DD HH:MM."
            )
            return

        try:
            task_id = create_task(database, title, deadline, priority)
        except ValueError as exc:
            await update.effective_message.reply_text(str(exc))
            return

        await update.effective_message.reply_text(
            f"Added task #{task_id}: {title}"
            + (f"\nDeadline: {deadline}" if deadline else "")
            + f"\nPriority: {priority}"
        )

    async def tasks_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await authorized(update, context):
            return
        status = context.args[0].lower() if context.args else "open"
        try:
            tasks = list_tasks(database, status)
        except ValueError as exc:
            await update.effective_message.reply_text(str(exc))
            return
        if not tasks:
            await update.effective_message.reply_text(f"No {status} tasks.")
            return
        await update.effective_message.reply_text(
            "\n".join(format_task(task) for task in tasks)
        )

    async def update_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await authorized(update, context):
            return
        if len(context.args) < 3:
            await update.effective_message.reply_text(
                "Usage: /update ID title=... | deadline=YYYY-MM-DD HH:MM | priority=high"
            )
            return
        try:
            task_id = int(context.args[0])
        except ValueError:
            await update.effective_message.reply_text("Task ID must be a number.")
            return

        raw = " ".join(context.args[1:])
        changes: dict[str, object] = {}
        for part in re.split(r"\s*\|\s*", raw):
            if "=" not in part:
                continue
            key, value = (item.strip() for item in part.split("=", 1))
            if key == "deadline":
                deadline = parse_deadline(value)
                if not deadline:
                    await update.effective_message.reply_text(
                        "Deadline must use YYYY-MM-DD or YYYY-MM-DD HH:MM."
                    )
                    return
                changes[key] = deadline
            elif key in {"title", "priority"}:
                changes[key] = value.lower() if key == "priority" else value
            elif key == "status":
                changes[key] = value.lower()
            else:
                await update.effective_message.reply_text(
                    "Only title, deadline, priority and status can be changed."
                )
                return

        try:
            updated = update_task(database, task_id, **changes)
        except ValueError as exc:
            await update.effective_message.reply_text(str(exc))
            return
        await update.effective_message.reply_text(
            f"Task #{task_id} updated." if updated else f"Task #{task_id} was not found."
        )

    async def done_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await authorized(update, context):
            return
        if not context.args:
            await update.effective_message.reply_text("Usage: /done ID")
            return
        try:
            task_id = int(context.args[0])
        except ValueError:
            await update.effective_message.reply_text("Task ID must be a number.")
            return
        completed = complete_task(database, task_id)
        await update.effective_message.reply_text(
            f"Task #{task_id} completed. Nice work! 🎉"
            if completed
            else f"Task #{task_id} was not found."
        )

    async def text_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await authorized(update, context):
            return
        text = (update.effective_message.text or "").strip()

        waiting_message_id = waiting_for_reply.pop(update.effective_user.id, None)
        if waiting_message_id:
            pending_external_actions[update.effective_user.id] = {
                "kind": "gmail_draft",
                "message_id": waiting_message_id,
                "reply_text": text,
            }
            keyboard = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("✅ Create draft", callback_data="confirm:yes"),
                        InlineKeyboardButton("❌ Cancel", callback_data="confirm:no"),
                    ]
                ]
            )
            await update.effective_message.reply_text(
                "Please review the draft reply:\n\n"
                f"{text}\n\n"
                "This will create a Gmail draft, not send it.",
                reply_markup=keyboard,
            )
            return

        natural_task = re.match(
            r"^(?:add|create|new)?\s*task\s+(.+)$",
            text,
            flags=re.IGNORECASE,
        )
        if natural_task:
            raw = natural_task.group(1)
            parts = [part.strip() for part in raw.split("|")]
            title = parts[0]
            deadline = parse_deadline(parts[1]) if len(parts) > 1 else None
            priority = parts[2].lower() if len(parts) > 2 else "medium"
            try:
                task_id = create_task(database, title, deadline, priority)
            except ValueError as exc:
                await update.effective_message.reply_text(str(exc))
                return
            await update.effective_message.reply_text(
                f"Added task #{task_id}: {title}"
                + (f"\nDeadline: {deadline}" if deadline else "")
                + f"\nPriority: {priority}"
            )
            return

        await update.effective_message.reply_text(
            "Use /task to add, /tasks to list, /update ID field=value to change, "
            "or /done ID to complete a task."
        )

    async def google_login(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await authorized(update, context):
            return
        try:
            google_workspace.authorize()
        except Exception as exc:
            logger.exception("Google authorization failed")
            await update.effective_message.reply_text(
                f"Google connection failed: {exc.__class__.__name__}. "
                "Check credentials.json and try again."
            )
            return
        await update.effective_message.reply_text(
            "Google account connected for Gmail and Calendar. "
            "Yana can read Gmail and Calendar; drafts and Calendar changes require confirmation."
        )

    async def calendar_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await authorized(update, context):
            return
        try:
            events = google_workspace.calendar_events()
        except Exception as exc:
            logger.exception("Calendar listing failed")
            await update.effective_message.reply_text(
                "Calendar is not connected or could not be read. Use /googlelogin."
            )
            return
        if not events:
            await update.effective_message.reply_text("No upcoming Calendar events in the next 7 days.")
            return
        lines = []
        for event in events:
            start = event.get("start", {}).get("dateTime") or event.get("start", {}).get("date", "")
            lines.append(f"- {start} | {event.get('summary', '(No title)')}")
        await update.effective_message.reply_text("\n".join(lines))

    async def calendar_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await authorized(update, context):
            return
        raw = " ".join(context.args).strip()
        parts = [part.strip() for part in raw.split("|")]
        if len(parts) != 3:
            await update.effective_message.reply_text(
                "Usage: /caladd TITLE | YYYY-MM-DD HH:MM | YYYY-MM-DD HH:MM"
            )
            return
        try:
            start = datetime.fromisoformat(parts[1])
            end = datetime.fromisoformat(parts[2])
        except ValueError:
            await update.effective_message.reply_text(
                "Dates must use YYYY-MM-DD HH:MM."
            )
            return
        if end <= start:
            await update.effective_message.reply_text("The end time must be after the start time.")
            return

        pending_external_actions[update.effective_user.id] = {
            "kind": "calendar_event",
            "title": parts[0],
            "start": start,
            "end": end,
        }
        keyboard = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("✅ Create event", callback_data="confirm:yes"),
                    InlineKeyboardButton("❌ Cancel", callback_data="confirm:no"),
                ]
            ]
        )
        await update.effective_message.reply_text(
            f"Confirm adding this Calendar event?\n"
            f"{parts[0]}\n"
            f"{start.isoformat(timespec='minutes')} to {end.isoformat(timespec='minutes')}\n"
            "Choose an option below.",
            reply_markup=keyboard,
        )

    async def gmail_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await authorized(update, context):
            return
        try:
            messages = google_workspace.important_messages(
                limit=5,
                label_name="Internship Degree",
            )
        except Exception as exc:
            logger.exception("Gmail listing failed")
            await update.effective_message.reply_text(
                "I couldn't read the 'Internship Degree' label. "
                "Check that Gmail is connected and the label exists."
            )
            return
        if not messages:
            await update.effective_message.reply_text(
                "No messages found under the 'Internship Degree' Gmail label."
            )
            return
        for message in messages:
            message_id = message["id"]
            short_id = message_id[-12:]
            gmail_message_ids[short_id] = message_id
            keyboard = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "✍️ Short reply",
                            callback_data=f"reply:short:{short_id}",
                        ),
                        InlineKeyboardButton(
                            "📝 Formal reply",
                            callback_data=f"reply:formal:{short_id}",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "✏️ Write my own",
                            callback_data=f"reply:custom:{short_id}",
                        )
                    ],
                ]
            )
            await update.effective_message.reply_text(
                "📧 *Internship Degree*\n"
                f"*From:* {message['from']}\n"
                f"*Subject:* {message['subject']}\n"
                f"*Status:* {'📩 Receiver reply' if message['reply_from_receiver'] else 'Outbound/new email'}\n"
                f"{message['snippet']}",
                reply_markup=keyboard,
                parse_mode="Markdown",
            )

    async def gmail_replies(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await authorized(update, context):
            return
        try:
            messages = google_workspace.important_messages(
                limit=20,
                label_name="Internship Degree",
            )
            replies = [
                message for message in messages
                if message["reply_from_receiver"]
            ]
        except Exception as exc:
            logger.exception("Gmail reply check failed")
            await update.effective_message.reply_text(
                "I couldn't check the 'Internship Degree' label. "
                "Use /googlelogin first."
            )
            return
        if not replies:
            await update.effective_message.reply_text(
                "No receiver replies found under 'Internship Degree' in the last 30 days."
            )
            return

        await update.effective_message.reply_text(
            f"📩 I found {len(replies)} receiver reply/replies:"
        )
        for message in replies:
            await update.effective_message.reply_text(
                f"*From:* {message['from']}\n"
                f"*Subject:* {message['subject']}\n"
                f"{message['snippet']}",
                parse_mode="Markdown",
            )

    async def gmail_draft(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await authorized(update, context):
            return
        raw = " ".join(context.args).strip()
        parts = [part.strip() for part in raw.split("|", 1)]
        if len(parts) != 2:
            await update.effective_message.reply_text(
                "Usage: /gmaildraft MESSAGE_ID | Reply text"
            )
            return
        pending_external_actions[update.effective_user.id] = {
            "kind": "gmail_draft",
            "message_id": parts[0],
            "reply_text": parts[1],
        }
        keyboard = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("✅ Create draft", callback_data="confirm:yes"),
                    InlineKeyboardButton("❌ Cancel", callback_data="confirm:no"),
                ]
            ]
        )
        await update.effective_message.reply_text(
            "Confirm creating this Gmail draft?\n"
            f"Message: {parts[0]}\n"
            f"Reply: {parts[1]}\n"
            "Choose an option below.",
            reply_markup=keyboard,
        )

    async def confirm_action(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await authorized(update, context):
            return
        action = pending_external_actions.pop(update.effective_user.id, None)
        if not action:
            await update.effective_message.reply_text("There is no pending action to confirm.")
            return
        try:
            if action["kind"] == "calendar_event":
                result = google_workspace.create_calendar_event(
                    action["title"],
                    action["start"],
                    action["end"],
                )
                await update.effective_message.reply_text(
                    f"Calendar event created: {result.get('htmlLink', result.get('summary', 'Done'))}"
                )
            else:
                result = google_workspace.create_draft_reply(
                    action["message_id"],
                    action["reply_text"],
                )
                await update.effective_message.reply_text(
                    f"Gmail draft created: #{result.get('id', 'unknown')}"
                )
        except Exception as exc:
            logger.exception("Confirmed Google action failed")
            await update.effective_message.reply_text(
                f"The Google action failed: {exc.__class__.__name__}. "
                "Use /googlelogin and try again."
            )

    async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if not query:
            return
        if not await authorized(update, context):
            await query.answer()
            return

        await query.answer()
        data = query.data or ""
        user_id = update.effective_user.id

        if data == "menu:gmail":
            await gmail_command(update, context)
        elif data == "menu:calendar":
            await calendar_command(update, context)
        elif data == "menu:tasks":
            await tasks_command(update, context)
        elif data == "menu:addtask":
            await query.edit_message_text(
                "To add a task, send:\n"
                "`/task TITLE | YYYY-MM-DD HH:MM | priority`",
                parse_mode="Markdown",
            )
        elif data.startswith("reply:") and data.count(":") >= 2:
            _, reply_kind, short_id = data.split(":", 2)
            message_id = gmail_message_ids.get(short_id)
            if not message_id:
                await query.edit_message_text("That email is no longer available. Run /gmail again.")
                return
            if reply_kind == "custom":
                waiting_for_reply[user_id] = message_id
                await query.edit_message_text(
                    "Write the reply text you want Yana to use for this email.\n"
                    "Yana will create a draft first; it will not send it."
                )
                return

            reply_text = (
                "Hi,\n\nThank you for your email. I will review this and get back to you soon.\n\n"
                "Best regards,\nAdryiana"
                if reply_kind == "short"
                else "Dear Sir/Madam,\n\n"
                "Thank you for your email. I have received your message and will review it promptly.\n\n"
                "Kind regards,\nAdryiana"
            )
            pending_external_actions[user_id] = {
                "kind": "gmail_draft",
                "message_id": message_id,
                "reply_text": reply_text,
            }
            keyboard = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("✅ Create draft", callback_data="confirm:yes"),
                        InlineKeyboardButton("❌ Cancel", callback_data="confirm:no"),
                    ]
                ]
            )
            await query.edit_message_text(
                "Please review the reply draft:\n\n"
                f"{reply_text}\n\n"
                "This creates a draft only.",
                reply_markup=keyboard,
            )
        elif data.startswith("confirm:"):
            action = pending_external_actions.pop(user_id, None)
            if data == "confirm:no":
                await query.edit_message_text("Cancelled. Nothing was changed.")
                return
            if not action:
                await query.edit_message_text("There is no pending action to confirm.")
                return
            try:
                if action["kind"] == "gmail_draft":
                    result = google_workspace.create_draft_reply(
                        action["message_id"],
                        action["reply_text"],
                    )
                    await query.edit_message_text(
                        f"✅ Gmail draft created: #{result.get('id', 'unknown')}"
                    )
                elif action["kind"] == "calendar_event":
                    result = google_workspace.create_calendar_event(
                        action["title"],
                        action["start"],
                        action["end"],
                    )
                    await query.edit_message_text(
                        f"✅ Calendar event created: "
                        f"{result.get('htmlLink', result.get('summary', 'Done'))}"
                    )
            except Exception as exc:
                logger.exception("Confirmed inline Google action failed")
                await query.edit_message_text(
                    f"❌ Google action failed: {exc.__class__.__name__}. "
                    "Use /googlelogin and try again."
                )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("task", task_command))
    application.add_handler(CommandHandler("tasks", tasks_command))
    application.add_handler(CommandHandler("update", update_command))
    application.add_handler(CommandHandler("done", done_command))
    application.add_handler(CommandHandler("googlelogin", google_login))
    application.add_handler(CommandHandler("calendar", calendar_command))
    application.add_handler(CommandHandler("caladd", calendar_add))
    application.add_handler(CommandHandler("gmail", gmail_command))
    application.add_handler(CommandHandler("gmailreplies", gmail_replies))
    application.add_handler(CommandHandler("gmaildraft", gmail_draft))
    application.add_handler(CommandHandler("confirm", confirm_action))
    application.add_handler(CallbackQueryHandler(button_callback))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_message))

    async def start_scheduler(application: Application) -> None:
        scheduler.start()

        async def notify_new_receiver_replies() -> None:
            try:
                messages = google_workspace.important_messages(
                    limit=20,
                    label_name="Internship Degree",
                )
                replies = [
                    message for message in messages
                    if message["reply_from_receiver"]
                ]
                if replies:
                    await application.bot.send_message(
                        chat_id=settings.telegram_user_id,
                        text=(
                            f"📩 Good morning! I found {len(replies)} receiver "
                            "reply/replies under 'Internship Degree'.\n"
                            "Send /gmailreplies to review them."
                        ),
                    )
            except Exception as exc:
                logger.exception("Daily Gmail receiver reply check failed")

        scheduler.add_job(
            notify_new_receiver_replies,
            trigger=CronTrigger(hour=8, minute=30),
            id="gmail-internship-replies",
            replace_existing=True,
        )

    async def stop_scheduler(application: Application) -> None:
        if scheduler.running:
            scheduler.shutdown(wait=False)

    application.post_init = start_scheduler
    application.post_shutdown = stop_scheduler
    application.run_polling(drop_pending_updates=True)


import base64
import re
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from pathlib import Path
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build


SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar.events",
]


class GoogleWorkspace:
    def __init__(self, client_secret: Path, token_file: Path, time_zone: str) -> None:
        self.client_secret = client_secret
        self.token_file = token_file
        self.time_zone = time_zone

    def authorized(self) -> bool:
        return self.token_file.exists()

    def authorize(self) -> None:
        if not self.client_secret.exists():
            raise FileNotFoundError(
                "Google credentials.json is missing. Download it from Google Cloud and place it in the Yana project folder."
            )

        credentials: Optional[Credentials] = None
        if self.token_file.exists():
            credentials = Credentials.from_authorized_user_file(
                str(self.token_file),
                SCOPES,
            )

        if not credentials or not credentials.valid:
            if credentials and credentials.expired and credentials.refresh_token:
                credentials.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.client_secret),
                    SCOPES,
                )
                credentials = flow.run_local_server(
                    port=0,
                    open_browser=True,
                    success_message="Yana connected successfully. You can close this browser tab.",
                )

            self.token_file.write_text(
                credentials.to_json(),
                encoding="utf-8",
            )

    def credentials(self) -> Credentials:
        if not self.token_file.exists():
            raise RuntimeError("Google access is not connected. Use /googlelogin.")
        credentials = Credentials.from_authorized_user_file(
            str(self.token_file),
            SCOPES,
        )
        if credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
            self.token_file.write_text(
                credentials.to_json(),
                encoding="utf-8",
            )
        return credentials

    def gmail_service(self):
        return build("gmail", "v1", credentials=self.credentials())

    def calendar_service(self):
        return build("calendar", "v3", credentials=self.credentials())

    def important_messages(
        self,
        limit: int = 5,
        label_name: str = "Internship Degree",
    ) -> list[dict]:
        service = self.gmail_service()
        profile = service.users().getProfile(userId="me").execute()
        account_email = profile.get("emailAddress", "").strip().casefold()
        label_id: Optional[str] = None
        labels = service.users().labels().list(userId="me").execute()
        for label in labels.get("labels", []):
            if label.get("name", "").casefold() == label_name.casefold():
                label_id = label["id"]
                break

        if not label_id:
            raise RuntimeError(
                f"Gmail label '{label_name}' was not found. Create that label in Gmail and try again."
            )

        response = (
            service.users()
            .messages()
            .list(
                userId="me",
                labelIds=[label_id],
                maxResults=limit,
                q="newer_than:30d",
            )
            .execute()
        )

        messages = []
        for item in response.get("messages", []):
            message = (
                service.users()
                .messages()
                .get(
                    userId="me",
                    id=item["id"],
                    format="metadata",
                    metadataHeaders=["From", "Subject", "Date"],
                )
                .execute()
            )
            headers = {
                header["name"]: header["value"]
                for header in message.get("payload", {}).get("headers", [])
            }
            reply_from_receiver = False
            thread_id = message.get("threadId")
            if thread_id:
                thread = (
                    service.users()
                    .threads()
                    .get(
                        userId="me",
                        id=thread_id,
                        format="metadata",
                        metadataHeaders=["From"],
                    )
                    .execute()
                )
                thread_messages = thread.get("messages", [])
                if thread_messages:
                    last_message = thread_messages[-1]
                    last_headers = {
                        header["name"]: header["value"]
                        for header in last_message.get("payload", {}).get("headers", [])
                    }
                    from_value = last_headers.get("From", "")
                    sender_matches = re.findall(
                        r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}",
                        from_value,
                    )
                    sender_email = sender_matches[-1].casefold() if sender_matches else ""
                    reply_from_receiver = bool(
                        sender_email and sender_email != account_email
                    )
            messages.append(
                {
                    "id": item["id"],
                    "from": headers.get("From", ""),
                    "subject": headers.get("Subject", "(No subject)"),
                    "date": headers.get("Date", ""),
                    "snippet": message.get("snippet", ""),
                    "thread_id": thread_id,
                    "reply_from_receiver": reply_from_receiver,
                }
            )
        return messages

    def create_draft_reply(
        self,
        message_id: str,
        reply_text: str,
    ) -> dict:
        service = self.gmail_service()
        original = (
            service.users()
            .messages()
            .get(
                userId="me",
                id=message_id,
                format="metadata",
                metadataHeaders=["From", "To", "Subject", "Message-ID"],
            )
            .execute()
        )
        headers = {
            header["name"]: header["value"]
            for header in original.get("payload", {}).get("headers", [])
        }

        subject = headers.get("Subject", "")
        if not subject.lower().startswith("re:"):
            subject = f"Re: {subject}"

        mime_message = MIMEText(reply_text)
        mime_message["To"] = headers.get("From", "")
        mime_message["Subject"] = subject
        if headers.get("Message-ID"):
            mime_message["In-Reply-To"] = headers["Message-ID"]
            mime_message["References"] = headers["Message-ID"]

        encoded = base64.urlsafe_b64encode(
            mime_message.as_bytes()
        ).decode("ascii")
        return (
            service.users()
            .drafts()
            .create(
                userId="me",
                body={
                    "message": {
                        "raw": encoded,
                        "threadId": original.get("threadId"),
                    }
                },
            )
            .execute()
        )

    def calendar_events(self, days: int = 7, limit: int = 10) -> list[dict]:
        service = self.calendar_service()
        now = datetime.now(timezone.utc)
        result = (
            service.events()
            .list(
                calendarId="primary",
                timeMin=now.isoformat(),
                timeMax=(now + timedelta(days=days)).isoformat(),
                maxResults=limit,
                singleEvents=True,
                orderBy="startTime",
            )
            .execute()
        )
        return result.get("items", [])

    def create_calendar_event(
        self,
        title: str,
        start: datetime,
        end: datetime,
        description: str = "",
    ) -> dict:
        service = self.calendar_service()
        event = {
            "summary": title,
            "description": description,
            "start": {
                "dateTime": start.isoformat(),
                "timeZone": self.time_zone,
            },
            "end": {
                "dateTime": end.isoformat(),
                "timeZone": self.time_zone,
            },
        }
        return (
            service.events()
            .insert(calendarId="primary", body=event)
            .execute()
        )

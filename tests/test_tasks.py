import tempfile
import unittest
from pathlib import Path

from yana.agent import AIProvider
from yana.database import Database
from yana.tools.google_workspace import GoogleWorkspace
from yana.tools.tasks import (
    complete_task,
    create_task,
    list_tasks,
    update_task,
)


class TaskTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Database(Path(directory.name) / "test.db")

    def test_create_list_and_complete_task(self) -> None:
        task_id = create_task(
            self.database,
            "Prepare progress report",
            "2026-12-24T09:00",
            "high",
        )

        open_tasks = list_tasks(self.database, "open")
        self.assertEqual(open_tasks[0]["id"], task_id)
        self.assertEqual(open_tasks[0]["title"], "Prepare progress report")
        self.assertEqual(open_tasks[0]["priority"], "high")

        self.assertTrue(complete_task(self.database, task_id))
        completed = list_tasks(self.database, "completed")
        self.assertEqual(len(completed), 1)
        self.assertEqual(completed[0]["status"], "completed")

    def test_update_task_fields(self) -> None:
        task_id = create_task(self.database, "Old title")
        updated = update_task(
            self.database,
            task_id,
            title="New title",
            priority="urgent",
            deadline="2026-12-25T17:30",
        )
        self.assertTrue(updated)

        task = list_tasks(self.database, "open")[0]
        self.assertEqual(task["title"], "New title")
        self.assertEqual(task["priority"], "urgent")
        self.assertEqual(task["deadline"], "2026-12-25T17:30")

    def test_invalid_priority_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            create_task(self.database, "Invalid priority", priority="extreme")


class AIProviderTests(unittest.TestCase):
    def test_gemini_is_recognized(self) -> None:
        provider = AIProvider("gemini", "test-key", "gemini-2.5-flash")
        self.assertTrue(provider.is_available())


class GoogleWorkspaceTests(unittest.TestCase):
    def test_google_workspace_requires_local_authorization(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            workspace = GoogleWorkspace(
                Path(directory) / "credentials.json",
                Path(directory) / "google-token.json",
                "Asia/Kuala_Lumpur",
            )
            self.assertFalse(workspace.authorized())


if __name__ == "__main__":
    unittest.main()

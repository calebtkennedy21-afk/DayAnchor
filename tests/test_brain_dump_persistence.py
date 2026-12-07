import ast
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from settings_serialization import dumps_json_safe


class FakeDatabase:
    def __init__(self, settings):
        self.settings = deepcopy(settings)
        self.tasks = []
        self.fail_settings_update = False

    def connect(self):
        database = self

        class Connection:
            def __enter__(self):
                self.settings = deepcopy(database.settings)
                self.tasks = deepcopy(database.tasks)
                return self

            def __exit__(self, exc_type, exc, traceback):
                if exc_type is None:
                    database.settings = self.settings
                    database.tasks = self.tasks

            def cursor(self):
                return Cursor(self)

        class Cursor:
            def __init__(self, connection):
                self.connection = connection

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, query, params=None):
                if query.startswith("SELECT payload"):
                    self.row = (json.dumps(self.connection.settings),)
                elif query.lstrip().startswith("INSERT INTO tasks"):
                    self.connection.tasks.append(params)
                elif query.startswith("UPDATE app_settings"):
                    if database.fail_settings_update:
                        raise ValueError("simulated write failure")
                    self.connection.settings = json.loads(params[0])

            def fetchone(self):
                return self.row

        return Connection()


def load_save_function(database, state):
    source = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    tree = ast.parse(source.read_text())
    node = next(item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == "save_brain_dump_changes")
    module = ast.Module(body=[node], type_ignores=[])
    namespace = {
        "db_enabled": lambda: True,
        "DB_ERROR": None,
        "get_connection": database.connect,
        "dumps_json_safe": dumps_json_safe,
        "json": json,
        "DEFAULT_APP_SETTINGS": {"brain_dump_entries": [], "quick_reminders": []},
        "mountain_today": lambda: date(2026, 9, 8),
        "st": SimpleNamespace(session_state=state),
    }
    exec(compile(module, str(source), "exec"), namespace)
    return namespace["save_brain_dump_changes"]


def test_task_and_inbox_commit_atomically_and_replay_is_rejected():
    original = {"brain_dump_entries": [{"dump_id": "one", "status": "new"}], "quick_reminders": []}
    database = FakeDatabase(original)
    state = {}
    save = load_save_function(database, state)
    updates = {"brain_dump_entries": [{"dump_id": "one", "status": "ai_converted"}]}
    tasks = [{"title": "Call clinic", "description": "Call clinic", "category": "Clinic",
              "priority": "medium", "due_date": None, "scheduled_date": None, "scheduled_time": None}]
    save(original, updates, tasks)
    assert len(database.tasks) == 1
    assert database.settings["brain_dump_entries"][0]["status"] == "ai_converted"
    with pytest.raises(ValueError, match="another session"):
        save(original, updates, tasks)
    assert len(database.tasks) == 1


def test_failed_settings_write_rolls_back_tasks_and_keeps_original():
    original = {"brain_dump_entries": [{"dump_id": "one", "status": "new"}], "quick_reminders": []}
    database = FakeDatabase(original)
    database.fail_settings_update = True
    state = {}
    save = load_save_function(database, state)
    task = {"title": "Call clinic", "description": "Call clinic", "category": "Clinic",
            "priority": "medium", "due_date": None, "scheduled_date": None, "scheduled_time": None}
    with pytest.raises(ValueError, match="simulated"):
        save(original, {"brain_dump_entries": [{"dump_id": "one", "status": "ai_converted"}]}, [task])
    assert database.settings == original
    assert database.tasks == []
    assert state == {}

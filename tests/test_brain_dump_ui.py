import ast
import socket
from pathlib import Path

import ai_workflows
from streamlit.testing.v1 import AppTest


def offline_app(monkeypatch):
    for name in (
        "DATABASE_URL", "DATABASE_PUBLIC_URL", "PGHOST", "PGPORT", "PGUSER",
        "PGPASSWORD", "PGDATABASE", "OPENAI_API_KEY", "NEWSAPI_KEY",
        "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_ALERTS_ENABLED",
    ):
        monkeypatch.delenv(name, raising=False)

    def blocked_network(*args, **kwargs):
        raise OSError("Network disabled")

    monkeypatch.setattr(socket.socket, "connect", blocked_network)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked_network)
    monkeypatch.setattr(socket, "create_connection", blocked_network)
    source = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    app = AppTest.from_file(str(source), default_timeout=30)
    app.session_state["current_page"] = "Brain Dump"
    return app


def test_review_corrections_partial_save_and_repeated_reruns(monkeypatch):
    def triage(entries, **kwargs):
        dump_id = entries[0]["dump_id"]
        return [
            {"dump_id": dump_id, "source_text": "Prepare clinic huddle", "item_type": "task",
             "title": "Prepare huddle", "category": "Clinic", "priority": "medium"},
            {"dump_id": dump_id, "source_text": "buy milk", "item_type": "reminder",
             "title": "Buy milk", "category": "Personal", "priority": "medium"},
        ], ""

    monkeypatch.setattr(ai_workflows, "generate_brain_dump_triage", triage)
    app = offline_app(monkeypatch).run()
    assert not app.exception
    app.text_area(key="brain_dump_page_draft").set_value("Prepare clinic huddle and buy milk")
    next(button for button in app.button if button.label == "Capture brain dump").click().run()
    assert not app.exception
    assert len(app.session_state["app_settings"]["brain_dump_entries"]) == 1
    app.button(key="brain_dump_page_analyze").click().run()
    assert not app.exception
    proposals = app.session_state["brain_dump_page_ai_triage"]
    first, second = [proposal["_review_id"] for proposal in proposals]
    app.selectbox(key=f"brain_dump_page_ai_category_{first}").set_value("Personal")
    app.text_input(key=f"brain_dump_page_ai_title_{first}").set_value("Corrected huddle")
    app.checkbox(key=f"brain_dump_page_ai_apply_{second}").uncheck()
    app.button(key="brain_dump_page_apply_ai").click().run()
    assert not app.exception
    tasks = app.session_state["tasks"]
    assert len(tasks) == 1
    assert tasks[0]["title"] == "Corrected huddle"
    assert tasks[0]["category"] == "Personal"
    assert tasks[0]["due_date"] is None
    entries = app.session_state["app_settings"]["brain_dump_entries"]
    assert entries[0]["status"] == "new"
    assert entries[0]["original_text"] == "Prepare clinic huddle and buy milk"
    assert entries[0]["raw_text"] == "buy milk"
    assert len([item for item in entries if item["status"] == "new"]) == 1
    app.run()
    assert len(app.session_state["tasks"]) == 1
    app.text_area(key="brain_dump_page_draft").set_value("Prepare clinic huddle and buy milk")
    next(button for button in app.button if button.label == "Capture brain dump").click().run()
    assert len(app.session_state["app_settings"]["brain_dump_entries"]) == 1
    assert any("last five minutes" in warning.value for warning in app.warning)
    assert not app.session_state["surgical_cases"]


def test_ai_unavailable_keeps_capture_and_marks_basic_parse_for_review(monkeypatch):
    app = offline_app(monkeypatch).run()
    app.text_area(key="brain_dump_page_draft").set_value("A thought to review")
    next(button for button in app.button if button.label == "Capture brain dump").click().run()
    app.button(key="brain_dump_page_analyze").click().run()
    assert not app.exception
    assert any("not configured" in warning.value for warning in app.warning)
    proposals = app.session_state["brain_dump_page_ai_triage"]
    assert proposals[0]["needs_confirmation"]
    assert not app.checkbox(key=f"brain_dump_page_ai_apply_{proposals[0]['_review_id']}").value
    assert app.session_state["app_settings"]["brain_dump_entries"][0]["raw_text"] == "A thought to review"


def test_family_task_keeps_legacy_personal_destination(monkeypatch):
    def triage(entries, **kwargs):
        return [{"dump_id": entries[0]["dump_id"], "source_text": "Call about family plans",
                 "item_type": "task", "title": "Call about family plans",
                 "category": "Family", "priority": "medium"}], ""

    monkeypatch.setattr(ai_workflows, "generate_brain_dump_triage", triage)
    app = offline_app(monkeypatch).run()
    app.text_area(key="brain_dump_page_draft").set_value("Call about family plans")
    next(button for button in app.button if button.label == "Capture brain dump").click().run()
    app.button(key="brain_dump_page_analyze").click().run()
    proposal = app.session_state["brain_dump_page_ai_triage"][0]
    key = proposal["_review_id"]
    app.button(key="brain_dump_page_apply_ai").click().run()
    assert not app.exception
    assert app.session_state["tasks"][0]["category"] == "Personal"
    assert "[Family]" in app.session_state["tasks"][0]["description"]


def test_legacy_family_entry_manual_task_conversion(monkeypatch):
    app = offline_app(monkeypatch)
    app.session_state["app_settings"] = {
        "brain_dump_entries": [{"dump_id": "legacy", "raw_text": "family call",
                                "title": "call", "item_type": "task",
                                "category": "Family", "priority": "medium", "status": "new"}]
    }
    app.run()
    app.button(key="brain_dump_page_task_legacy").click().run()
    assert not app.exception
    assert app.session_state["tasks"][0]["category"] == "Personal"
    assert app.session_state["tasks"][0]["description"] == "[Family] family call"


def test_omitted_paragraph_content_remains_in_inbox_and_no_repeat(monkeypatch):
    def triage(entries, **kwargs):
        assert entries[0]["raw_text"] == "Call clinic and buy milk"
        return [{"dump_id": entries[0]["dump_id"], "source_text": "Call clinic",
                 "item_type": "task", "title": "Call clinic", "category": "Clinic", "priority": "medium"}], ""

    monkeypatch.setattr(ai_workflows, "generate_brain_dump_triage", triage)
    app = offline_app(monkeypatch).run()
    app.text_area(key="brain_dump_page_draft").set_value("Call clinic and buy milk")
    next(b for b in app.button if b.label == "Capture brain dump").click().run()
    app.button(key="brain_dump_page_analyze").click().run()
    app.button(key="brain_dump_page_apply_ai").click().run()
    entry = app.session_state["app_settings"]["brain_dump_entries"][0]
    assert entry["status"] == "new"
    assert entry["raw_text"] == "buy milk"
    assert entry["original_text"] == "Call clinic and buy milk"
    assert any("Call clinic and buy milk" in item.value for item in app.text)
    app.run()
    app.button(key=f"brain_dump_page_task_{entry['dump_id']}").click().run()
    assert [t["title"] for t in app.session_state["tasks"]] == ["Call clinic", "buy milk"]
    assert app.session_state["app_settings"]["brain_dump_entries"][0]["original_text"] == "Call clinic and buy milk"


def test_full_excerpt_requires_final_review_and_can_restore_omission(monkeypatch):
    def triage(entries, **kwargs):
        return [{"dump_id": entries[0]["dump_id"], "source_text": entries[0]["raw_text"],
                 "item_type": "task", "title": "Call clinic", "category": "Clinic", "priority": "medium"}], ""

    monkeypatch.setattr(ai_workflows, "generate_brain_dump_triage", triage)
    app = offline_app(monkeypatch).run()
    app.text_area(key="brain_dump_page_draft").set_value("Call clinic and buy milk")
    next(b for b in app.button if b.label == "Capture brain dump").click().run()
    app.button(key="brain_dump_page_analyze").click().run()
    app.button(key="brain_dump_page_apply_ai").click().run()
    entry = app.session_state["app_settings"]["brain_dump_entries"][0]
    assert entry["status"] == "ai_review"
    dump_id = entry["dump_id"]
    app.text_area(key=f"brain_dump_page_remaining_{dump_id}").set_value("buy milk")
    app.button(key=f"brain_dump_page_finish_{dump_id}").click().run()
    entry = app.session_state["app_settings"]["brain_dump_entries"][0]
    assert entry["status"] == "new"
    assert entry["raw_text"] == "buy milk"
    assert entry["original_text"] == "Call clinic and buy milk"
    assert len(app.session_state["tasks"]) == 1


def test_reanalysis_receives_only_unprocessed_content(monkeypatch):
    seen = []

    def triage(entries, **kwargs):
        raw = entries[0]["raw_text"]
        seen.append(raw)
        excerpt = "Call clinic" if len(seen) == 1 else "buy milk"
        return [{"dump_id": entries[0]["dump_id"], "source_text": excerpt,
                 "item_type": "task", "title": excerpt, "category": "Personal", "priority": "medium"}], ""

    monkeypatch.setattr(ai_workflows, "generate_brain_dump_triage", triage)
    app = offline_app(monkeypatch).run()
    app.text_area(key="brain_dump_page_draft").set_value("Call clinic and buy milk")
    next(b for b in app.button if b.label == "Capture brain dump").click().run()
    app.button(key="brain_dump_page_analyze").click().run()
    app.button(key="brain_dump_page_apply_ai").click().run()
    app.button(key="brain_dump_page_analyze").click().run()
    app.button(key="brain_dump_page_apply_ai").click().run()
    assert not app.exception
    assert seen == ["Call clinic and buy milk", "buy milk"]
    assert [t["title"] for t in app.session_state["tasks"]] == ["Call clinic", "buy milk"]
    assert app.session_state["app_settings"]["brain_dump_entries"][0]["original_text"] == "Call clinic and buy milk"


def test_capture_save_failure_keeps_draft():
    source = (Path(__file__).resolve().parents[1] / "streamlit_app.py").read_text()
    tree = ast.parse(source)
    names = {"apply_brain_dump_decision", "save_brain_dump_changes", "render_brain_dump_panel"}
    definitions = "\n\n".join(ast.get_source_segment(source, node) for node in tree.body
                              if isinstance(node, ast.FunctionDef) and node.name in names)
    script = """
import html, json, psycopg, streamlit as st
from copy import deepcopy
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo
import ai_workflows
from brain_dump_core import is_repeated_capture, parse_brain_dump
MOUNTAIN_TIMEZONE = ZoneInfo("America/Denver")
def mountain_today(): return datetime.now(MOUNTAIN_TIMEZONE).date()
def db_enabled(): return False
DB_ERROR = "unavailable"
""" + definitions + """
render_brain_dump_panel({"brain_dump_entries": []}, panel_key="test_dump")
"""
    app = AppTest.from_string(script).run()
    app.text_area(key="test_dump_draft").set_value("Do not lose this draft")
    next(button for button in app.button if button.label == "Capture brain dump").click().run()
    assert not app.exception
    assert any("Could not save" in error.value for error in app.error)
    assert app.text_area(key="test_dump_draft").value == "Do not lose this draft"

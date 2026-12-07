from datetime import date
from pathlib import Path
import socket

import daily_planning
from streamlit.testing.v1 import AppTest


SCRIPT = """
import streamlit as st
from datetime import date
from daily_planning_ui import render_daily_plan
if "calls" not in st.session_state: st.session_state.calls = 0
if "records" not in st.session_state:
    st.session_state.records = [
        {"id": 1, "title": "Clinic follow-up", "category": "Clinic", "priority": "high", "status": "todo", "due_date": date(2026, 9, 7)},
        {"id": 2, "title": "Buy groceries", "category": "Personal", "priority": "medium", "status": "todo"},
    ]
def generate(context):
    st.session_state.calls += 1
    return {"priorities": ["T1"], "flexible": ["T2"], "deferred": [], "delegate": [], "structure": [{"period": "morning", "tasks": ["T1"]}]}, ""
deps = {
    "normalize_family_schedule_items": lambda items: items,
    "expand_family_schedule_items": lambda items, **kwargs: items,
    "normalize_quick_reminders": lambda items: items,
    "load_daily_history_sources": lambda day: ([], []),
    "generate_daily_plan": generate,
}
render_daily_plan(st.session_state.records, {}, [], date(2026, 9, 8), deps, st)
"""


def test_review_acceptance_reruns_and_no_record_mutation():
    app = AppTest.from_string(SCRIPT).run()
    assert not app.exception
    assert app.session_state["calls"] == 0
    app.button(key="daily_plan_generate").click().run()
    assert not app.exception
    assert app.session_state["calls"] == 1
    assert not app.session_state["daily_plan_proposal"]["accepted"]
    app.multiselect(key="daily_plan_primary").set_value(["T2"]).run()
    assert app.session_state["calls"] == 1
    app.button(key="daily_plan_accept").click().run()
    assert app.session_state["daily_plan_proposal"]["accepted"]
    assert app.session_state["daily_plan_proposal"]["accepted_adjustments"]["priorities"] == ["T2"]
    assert len(app.session_state["records"]) == 2
    assert app.session_state["records"][0]["status"] == "todo"
    app.run()
    assert app.session_state["calls"] == 1
    app.date_input(key="daily_plan_date").set_value(date(2026, 9, 9)).run()
    assert any("changed" in warning.value for warning in app.warning)
    assert app.session_state["calls"] == 1


def test_real_planner_includes_accepted_brain_dump_task_without_new_records(monkeypatch):
    for name in ("DATABASE_URL", "DATABASE_PUBLIC_URL", "PGHOST", "PGPORT", "PGUSER",
                 "PGPASSWORD", "PGDATABASE", "OPENAI_API_KEY", "NEWSAPI_KEY",
                 "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_ALERTS_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    def blocked(*args, **kwargs):
        raise OSError("Network disabled")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    received = []
    def generate(context, **kwargs):
        received.append(context)
        return {"priorities": ["T1"], "flexible": [], "deferred": [], "delegate": [], "structure": []}, ""
    monkeypatch.setattr(daily_planning, "generate_daily_plan", generate)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py"), default_timeout=30)
    app.session_state["current_page"] = "Planner"
    app.session_state["tasks"] = [{"id": 77, "title": "Synthetic captured follow-up",
                                    "description": "accepted brain dump", "category": "Clinic",
                                    "priority": "high", "status": "todo", "created_date": date(2026, 9, 8),
                                    "due_date": date(2026, 9, 9), "scheduled_date": None, "scheduled_time": None}]
    app.run()
    assert not app.exception
    app.button(key="daily_plan_generate").click().run()
    assert not app.exception
    assert len(received) == 1
    assert len(received[0]["items"]) == 1 and received[0]["items"][0]["ref"] == "T1"
    assert "Synthetic captured follow-up" not in str(received)
    app.button(key="daily_plan_accept").click().run()
    assert len(app.session_state["tasks"]) == 1


def test_unavailable_ai_keeps_existing_records():
    failure_script = SCRIPT.replace(
        'return {"priorities": ["T1"], "flexible": ["T2"], "deferred": [], "delegate": [], "structure": [{"period": "morning", "tasks": ["T1"]}]}, ""',
        'return None, "AI is unavailable."',
    )
    app = AppTest.from_string(failure_script).run()
    app.button(key="daily_plan_generate").click().run()
    assert not app.exception
    assert any("unavailable" in warning.value for warning in app.warning)
    assert len(app.session_state["records"]) == 2
    assert "daily_plan_proposal" not in app.session_state

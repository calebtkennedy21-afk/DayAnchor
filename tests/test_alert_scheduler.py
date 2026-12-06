from datetime import date, time

import alert_scheduler
import telegram_alerts
import telegram_inbox
from alert_scheduler import _expand_family_items, _normalize_reminders


def test_scheduler_normalizes_json_reminder_dates_and_times():
    reminders = _normalize_reminders(
        [{"reminder_id": "r1", "text": "Call school", "remind_date": "2026-09-08", "remind_time": "09:15:00"}]
    )

    assert reminders[0]["remind_date"] == date(2026, 9, 8)
    assert reminders[0]["remind_time"] == time(9, 15)


def test_scheduler_expands_recurring_family_events():
    events = _expand_family_items(
        [
            {
                "item_id": "family_1",
                "title": "School pickup",
                "start_date": "2026-09-01",
                "start_time": "15:30",
                "recurrence_rule": "weekly",
                "recurrence_interval": 1,
            }
        ],
        anchor_day=date(2026, 9, 8),
        window_days=3,
    )

    assert len(events) == 1
    assert events[0]["start_date"] == date(2026, 9, 8)
    assert events[0]["start_time"] == time(15, 30)


def _run_scheduler_once(monkeypatch, config):
    calls = {"rollover": 0, "inbound": 0, "flush": 0, "alerts": 0}
    connection = type("Connection", (), {"commit": lambda self: None})()

    monkeypatch.setattr(alert_scheduler, "load_state", lambda _connection: ([], {}))
    monkeypatch.setattr(
        telegram_alerts,
        "build_telegram_config",
        lambda _settings, _environ: config,
    )
    monkeypatch.setattr(
        alert_scheduler,
        "run_autopilot_rollover",
        lambda *_args, **_kwargs: calls.__setitem__("rollover", calls["rollover"] + 1) or 0,
    )
    monkeypatch.setattr(
        telegram_inbox,
        "process_updates",
        lambda *_args, **_kwargs: calls.__setitem__("inbound", calls["inbound"] + 1)
        or {"handled": 0, "ignored": 0, "error": ""},
    )
    monkeypatch.setattr(
        telegram_inbox,
        "flush_pending_notifications",
        lambda *_args, **_kwargs: calls.__setitem__("flush", calls["flush"] + 1) or 0,
    )
    monkeypatch.setattr(
        telegram_alerts,
        "prune_alert_history",
        lambda history, **_kwargs: history or {},
    )
    monkeypatch.setattr(
        telegram_alerts,
        "collect_due_alerts",
        lambda *_args, **_kwargs: calls.__setitem__("alerts", calls["alerts"] + 1) or [],
    )
    monkeypatch.setattr(alert_scheduler, "save_alert_state", lambda *_args: None)

    result = alert_scheduler.run_once(connection)
    return result, calls


def test_scheduler_keeps_outbound_alerts_separate_from_rollover_and_inbound(monkeypatch):
    monkeypatch.delenv("ALERT_SCHEDULER_ROLLOVER_ENABLED", raising=False)
    monkeypatch.delenv("TELEGRAM_INBOUND_COMMANDS_ENABLED", raising=False)
    config = {
        "enabled": True,
        "bot_token": "configured",
        "chat_id": "configured",
        "timezone": "America/Denver",
        "quiet_start": time(21, 30),
        "quiet_end": time(6, 0),
    }

    result, calls = _run_scheduler_once(monkeypatch, config)

    assert not result["skipped"]
    assert calls == {"rollover": 0, "inbound": 0, "flush": 1, "alerts": 1}


def test_scheduler_rollover_requires_explicit_environment_opt_in(monkeypatch):
    monkeypatch.setenv("ALERT_SCHEDULER_ROLLOVER_ENABLED", "true")
    monkeypatch.delenv("TELEGRAM_INBOUND_COMMANDS_ENABLED", raising=False)
    config = {
        "enabled": True,
        "bot_token": "",
        "chat_id": "",
        "timezone": "America/Denver",
        "quiet_start": time(21, 30),
        "quiet_end": time(6, 0),
    }

    _result, calls = _run_scheduler_once(monkeypatch, config)

    assert calls["rollover"] == 1
    assert calls["inbound"] == 0
    assert calls["alerts"] == 1


def test_telegram_inbound_commands_require_separate_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("ALERT_SCHEDULER_ROLLOVER_ENABLED", raising=False)
    monkeypatch.setenv("TELEGRAM_INBOUND_COMMANDS_ENABLED", "true")
    config = {
        "enabled": True,
        "bot_token": "configured",
        "chat_id": "configured",
        "timezone": "America/Denver",
        "quiet_start": time(21, 30),
        "quiet_end": time(6, 0),
    }

    _result, calls = _run_scheduler_once(monkeypatch, config)

    assert calls["rollover"] == 0
    assert calls["inbound"] == 1
    assert calls["flush"] == 1
    assert calls["alerts"] == 1
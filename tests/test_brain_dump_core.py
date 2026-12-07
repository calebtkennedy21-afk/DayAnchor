from datetime import date, datetime, time, timedelta, timezone

import pytest

from brain_dump_core import is_repeated_capture, parse_brain_dump, parse_brain_dump_line, remaining_brain_dump_text


def test_parse_brain_dump_line_classifies_and_extracts_task_metadata():
    result = parse_brain_dump_line(
        "tomorrow 9am high clinic call PT",
        today=date(2026, 9, 8),
    )

    assert result["item_type"] == "task"
    assert result["title"] == "call PT"
    assert result["category"] == "Clinic"
    assert result["priority"] == "high"
    assert result["due_date"] == date(2026, 9, 9)
    assert result["scheduled_time"] == time(9, 0)


def test_parse_brain_dump_supports_notes_reminders_and_ideas():
    results = parse_brain_dump(
        "remember to buy batteries tomorrow\nnote: ask about summer camp\nidea: Sunday meal prep",
        today=date(2026, 9, 8),
    )

    assert [item["item_type"] for item in results] == ["reminder", "note", "idea"]
    assert results[0]["due_date"] == date(2026, 9, 9)
    assert results[1]["title"] == "ask about summer camp"
    assert results[2]["due_date"] is None


def test_bare_weekday_matches_today_but_next_weekday_does_not():
    today = date(2026, 9, 7)  # Monday
    assert parse_brain_dump("call PT monday", today=today)[0]["due_date"] == today
    assert parse_brain_dump("call PT next monday", today=today)[0]["due_date"] == date(2026, 9, 14)


def test_tonight_is_today_and_invalid_times_do_not_crash():
    today = date(2026, 9, 8)
    assert parse_brain_dump_line("remind me tonight", today=today)["due_date"] == today
    assert parse_brain_dump_line("check the schedule at 25pm", today=today)["scheduled_time"] is None


def test_duplicate_capture_window_does_not_block_old_converted_thoughts():
    now = datetime(2026, 9, 8, 12, tzinfo=timezone.utc)
    entry = {"raw_text": "Buy milk", "status": "ai_converted", "created_at": now.isoformat()}
    assert is_repeated_capture(" buy MILK ", [entry], now + timedelta(minutes=5))
    assert not is_repeated_capture("Buy milk", [entry], now + timedelta(minutes=6))
    entry["status"] = "new"
    assert is_repeated_capture("Buy milk", [entry], now + timedelta(days=1))


def test_remaining_text_removes_only_nonoverlapping_accepted_excerpts():
    assert remaining_brain_dump_text("Call clinic and buy milk", ["Call clinic"]) == "buy milk"
    assert remaining_brain_dump_text("Call clinic and buy milk", ["Call clinic", "buy milk"]) == ""
    assert remaining_brain_dump_text("Call twice and Call twice", ["Call twice"]) == "Call twice"
    with pytest.raises(ValueError):
        remaining_brain_dump_text("Call clinic", ["Call clinic", "clinic"])

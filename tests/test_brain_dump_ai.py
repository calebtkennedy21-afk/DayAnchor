from datetime import date, time
import json
from types import SimpleNamespace

from ai_workflows import generate_brain_dump_triage, parse_brain_dump_triage


ENTRIES = [
    {
        "dump_id": "dump_1",
        "raw_text": "Call PT tomorrow at 9am",
        "title": "Call PT",
        "item_type": "task",
        "category": "Clinic",
        "priority": "medium",
        "status": "new",
    }
]


def test_brain_dump_triage_fallback_preserves_deterministic_parse():
    triage, error = generate_brain_dump_triage(
        ENTRIES,
        lambda: False,
        lambda: "",
        lambda: "gpt-4o-mini",
    )

    assert error == "AI is not configured; showing basic parser suggestions instead."
    assert triage[0]["dump_id"] == "dump_1"
    assert triage[0]["item_type"] == "task"
    assert "AI is not configured" in triage[0]["reason"]


def test_parse_brain_dump_triage_validates_ai_payload():
    text = '''```json
{"triage": [{"dump_id": "dump_1", "item_type": "reminder", "title": "Call PT", "description": "Call the PT office", "category": "Clinic", "priority": "high", "due_date": "2026-09-09", "scheduled_time": "09:00", "reason": "It is a follow-up reminder."}]}
```'''

    triage = parse_brain_dump_triage(text, ENTRIES)

    assert triage[0]["item_type"] == "reminder"
    assert triage[0]["due_date"] == date(2026, 9, 9)
    assert triage[0]["scheduled_date"] == date(2026, 9, 9)
    assert triage[0]["scheduled_time"] == time(9, 0)


def test_parse_brain_dump_triage_discards_unknown_entries():
    triage = parse_brain_dump_triage(
        '{"triage": [{"dump_id": "unknown", "item_type": "task", "title": "Ignore"}]}',
        ENTRIES,
    )

    assert triage == []


def fake_client(payload, calls):
    class Client:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(completions=self)

        def create(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=payload))])
    return Client


def run_ai(entries, payload, existing_tasks=None):
    calls = []
    result = generate_brain_dump_triage(
        entries, lambda: True, lambda: "test-key", lambda: "test-model",
        openai_cls=fake_client(payload, calls), existing_tasks=existing_tasks,
        today=date(2026, 9, 8), shared_context="PRIVATE_CONTEXT",
    )
    return result, calls


def test_mixed_paragraph_extracts_multiple_intents_and_keeps_context_local():
    raw = "Prepare clinic huddle tomorrow; remind me to buy milk Friday; note: the new workflow is helpful."
    entries = [{"dump_id": "one", "raw_text": raw, "status": "new"}]
    items = [
        {"dump_id": "one", "source_text": "Prepare clinic huddle tomorrow", "item_type": "task",
         "title": "Prepare clinic huddle", "category": "Clinic", "due_date": "2026-09-09"},
        {"dump_id": "one", "source_text": "remind me to buy milk Friday", "item_type": "reminder",
         "title": "Buy milk", "category": "Personal", "due_date": "2026-09-11"},
        {"dump_id": "one", "source_text": "note: the new workflow is helpful", "item_type": "note",
         "title": "The new workflow is helpful", "category": "Clinic"},
    ]
    (triage, warning), calls = run_ai(entries, json.dumps({"triage": items}), ["Buy milk", "PRIVATE_TASK_TITLE"])
    assert not warning
    assert [(p["item_type"], p["category"]) for p in triage] == [
        ("task", "Clinic"), ("reminder", "Personal"), ("note", "Clinic")
    ]
    assert [p["due_date"] for p in triage] == [date(2026, 9, 9), date(2026, 9, 11), None]
    assert triage[1]["duplicate"]
    prompt = str(calls[0]["messages"])
    assert "PRIVATE_TASK_TITLE" not in prompt
    assert "PRIVATE_CONTEXT" not in prompt
    assert "Never create or modify a surgical case" in prompt
    assert len(calls) == 1


def test_ambiguous_and_unsupported_dates_require_review():
    entries = [{"dump_id": "one", "raw_text": "Follow up with the team", "status": "new"}]
    payload = {"triage": [{"dump_id": "one", "source_text": "Follow up with the team",
                           "item_type": "task", "title": "Follow up with the team",
                           "category": None, "priority": "high", "due_date": "2026-09-09",
                           "scheduled_time": "09:00"}]}
    (triage, warning), _ = run_ai(entries, json.dumps(payload))
    assert not warning
    assert triage[0]["category"] is None
    assert triage[0]["needs_confirmation"]
    assert triage[0]["due_date"] is None
    assert triage[0]["scheduled_time"] is None


def test_relative_and_explicit_dates_are_verified():
    for raw, proposed, expected in [
        ("Call tomorrow", "2026-09-09", date(2026, 9, 9)),
        ("Call tonight", "2026-09-08", date(2026, 9, 8)),
        ("Call 2026-09-20", "2026-09-20", date(2026, 9, 20)),
        ("Call September 20, 2026", "2026-09-20", date(2026, 9, 20)),
        ("Call 09/20/2026", "2026-09-20", date(2026, 9, 20)),
        ("Call next week", "2026-09-14", None),
        ("Call tomorrow", "2026-09-10", None),
    ]:
        entries = [{"dump_id": "one", "raw_text": raw}]
        payload = json.dumps({"triage": [{"dump_id": "one", "source_text": raw, "item_type": "task",
                                          "title": "Call", "category": "Clinic", "due_date": proposed}]})
        (triage, _), _ = run_ai(entries, payload)
        assert triage[0]["due_date"] == expected
        if expected is None:
            assert triage[0]["needs_confirmation"]


def test_invalid_partial_output_keeps_entire_source_unprocessed():
    raw = "Call the clinic and buy milk."
    entries = [{"dump_id": "one", "raw_text": raw}]
    items = [
        {"dump_id": "one", "source_text": "Call the clinic", "title": "Call clinic",
         "item_type": "task", "category": "Clinic"},
        {"dump_id": "one", "source_text": "buy milk", "title": "Buy milk",
         "item_type": "surgical_case", "category": "Personal"},
    ]
    (triage, error), _ = run_ai(entries, json.dumps({"triage": items}))
    assert triage == []
    assert "incomplete" in error


def test_malformed_ai_and_unavailable_service_preserve_inbox():
    (triage, error), _ = run_ai(ENTRIES, '{"triage": [')
    assert not triage and "no valid" in error
    triage, error = generate_brain_dump_triage(
        ENTRIES, lambda: True, lambda: "", lambda: "test", openai_cls=None,
    )
    assert not triage and "unavailable" in error
    assert ENTRIES[0]["status"] == "new"


def test_repeated_ai_proposals_are_marked_as_possible_duplicates():
    raw = "Buy milk."
    entry = [{"dump_id": "one", "raw_text": raw}]
    item = {"dump_id": "one", "source_text": "Buy milk", "item_type": "task",
            "title": "Buy milk", "category": "Personal"}
    (triage, warning), _ = run_ai(entry, json.dumps({"triage": [item, item]}))
    assert not warning
    assert [p["duplicate"] for p in triage] == [False, True]


def test_failed_ai_call_is_explicit_and_does_not_change_entries():
    class BrokenClient:
        def __init__(self, api_key):
            raise OSError("network unavailable")

    triage, error = generate_brain_dump_triage(
        ENTRIES, lambda: True, lambda: "test-key", lambda: "test-model", openai_cls=BrokenClient,
    )
    assert not triage
    assert "failed" in error
    assert ENTRIES[0]["status"] == "new"


def test_model_response_without_source_excerpt_stays_in_inbox():
    entries = [{"dump_id": "one", "raw_text": "Call clinic and buy milk", "status": "new"}]
    payload = {"triage": [{"dump_id": "one", "item_type": "task", "title": "Call clinic", "category": "Clinic"}]}
    (triage, warning), _ = run_ai(entries, json.dumps(payload))
    assert not triage
    assert "incomplete" in warning
    assert entries[0]["status"] == "new"


def test_processing_limit_keeps_omitted_entries_and_oversized_paragraph():
    entries = [{"dump_id": f"id_{i}", "raw_text": f"Task {i}", "status": "new"} for i in range(31)]
    items = [{"dump_id": f"id_{i}", "source_text": f"Task {i}", "item_type": "task",
              "title": f"Task {i}", "category": "Personal"} for i in range(30)]
    (triage, warning), _ = run_ai(entries, json.dumps({"triage": items}))
    assert len(triage) == 30
    assert "30" in warning
    assert entries[30]["status"] == "new"
    raw = " ".join(f"Item{i}" for i in range(31))
    entry = [{"dump_id": "one", "raw_text": raw, "status": "new"}]
    items = [{"dump_id": "one", "source_text": f"Item{i}", "item_type": "task",
              "title": f"Item{i}", "category": "Personal"} for i in range(31)]
    (triage, warning), _ = run_ai(entry, json.dumps({"triage": items}))
    assert not triage
    assert "incomplete" in warning
    assert entry[0]["raw_text"] == raw and entry[0]["status"] == "new"

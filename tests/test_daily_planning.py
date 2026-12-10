import json
from datetime import date, time
from types import SimpleNamespace

from daily_planning import OpenAIError, build_planning_context, generate_daily_plan, rule_based_daily_plan, validate_daily_plan
from overview_core import resolve_planner_workspace


DAY = date(2026, 9, 8)


def task(id, **values):
    return {"id": id, "title": f"Private task {id}", "status": "todo",
            "category": "Clinic", "priority": "medium", **values}


def build(tasks=(), reminders=(), family=(), goals=(), history=None, mode="Auto"):
    workspace = resolve_planner_workspace(mode, DAY, ["Tuesday"], True, ["Monday"])
    return build_planning_context(DAY, workspace, tasks, reminders, family, goals, history or {"available": False})


def test_context_mixed_brain_dump_reminder_history_and_privacy():
    tasks = [task(1, due_date=DAY, category="Clinic"), task(2, category="Personal", due_date=date(2026, 9, 7)),
             task(3, status="completed"), task(1)]
    reminders = [{"text": "Private reminder", "status": "active", "remind_date": "2026-09-07"},
                 {"text": "dismissed", "status": "dismissed", "remind_date": "2026-09-08"}]
    family = [{"title": "Private family event", "start_date": DAY, "end_date": DAY, "start_time": time(9)}]
    context, labels, items, _ = build(tasks, reminders, family, [{"title": "Private goal", "status": "active"}])
    assert context["workspace"] == "Clinical"
    assert context["workspace_source"] == "schedule"
    assert context["timezone"] == "America/Denver"
    assert len([item for item in items if item["kind"] == "task"]) == 2
    assert {item["workspace"] for item in items if item["kind"] == "task"} == {"Clinic", "Personal"}
    assert context["history"]["available"] is False
    assert context["active_goals_count"] == 1
    assert "Private" not in json.dumps(context)
    assert any(label["id"] == 2 for label in labels.values() if label["kind"] == "task")
    assert any(item["kind"] == "reminder" and item["due"] == "2026-09-07" for item in items)


def test_personal_and_unconfirmed_days_are_not_invented():
    assert build(mode="Personal")[0]["workspace"] == "Personal"
    workspace = resolve_planner_workspace("Auto", DAY, ["Tuesday"], False, [])
    assert workspace["mode"] == "Balanced" and workspace["source"] == "unknown"


def test_conflict_and_unknown_workload_are_explicit():
    tasks = [task(1, scheduled_date=DAY, scheduled_time=time(9), scheduled_minutes=60),
             task(2, scheduled_date=DAY, scheduled_time=time(9, 30), scheduled_minutes=30),
             task(3, scheduled_date=DAY, scheduled_time=time(11))]
    context, _, _, conflicts = build(tasks)
    assert conflicts == [["T1", "T2"]]
    assert context["known_fixed_minutes"] == 90
    assert context["fixed_duration_unknown"] == 1
    assert context["capacity"] == "unknown"


def test_structured_plan_validates_refs_deferrals_and_fixed_commitments():
    context, _, _, _ = build([task(1), task(2), task(3, scheduled_date=DAY)])
    valid = {"priorities": ["T1"], "flexible": [], "delegate": [], "deferred": ["T2"],
             "structure": [{"period": "morning", "tasks": ["T1"]}]}
    assert validate_daily_plan(json.dumps(valid), context) == valid
    modified = {**valid, "priorities": ["T1", "T1", "unknown"], "flexible": ["T3", "T2"],
                "deferred": ["T3", "T2"],
                "structure": [{"period": "morning", "tasks": ["T3", "T1", {}, "unknown"]}]}
    assert validate_daily_plan(json.dumps(modified), context) == {
        "priorities": ["T1"], "flexible": ["T2"], "delegate": [], "deferred": [],
        "structure": [{"period": "morning", "tasks": ["T1"]}],
    }
    assert validate_daily_plan(json.dumps({"priorities": ["unknown"]}), context) is None
    assert validate_daily_plan("{", context) is None


def test_oversized_or_repeated_structure_is_trimmed():
    context, _, _, _ = build([task(i) for i in range(1, 5)])
    base = {"priorities": ["T1"], "flexible": [], "delegate": [], "deferred": []}
    blocks = [{"period": "morning", "tasks": ["T1", "T2", "T3", "T4"]},
              {"period": "evening", "tasks": ["T1"]}]
    assert validate_daily_plan(json.dumps({**base, "structure": blocks}), context)["structure"] == [
        {"period": "morning", "tasks": ["T1", "T2", "T3"]}
    ]


def test_fenced_json_missing_optional_fields_and_partial_invalid_output():
    context, _, _, _ = build([task(1), task(2, scheduled_date=DAY)])
    text = '```JSON\n{"priorities":[" t1 ", "T999"], "flexible":null, "structure":[{"period":" Morning ", "tasks":["T1","T2"]}, {"period":"night", "tasks":["T1"]}]}\n```'
    assert validate_daily_plan(text, context) == {
        "priorities": ["T1"], "flexible": [], "delegate": [], "deferred": [],
        "structure": [{"period": "morning", "tasks": ["T1"]}],
    }
    assert validate_daily_plan('{"priorities":["T1"]}', context)["priorities"] == ["T1"]
    assert validate_daily_plan('{"unrelated":[]}', context) is None


def test_generator_preserves_valid_recommendations_and_warns():
    context, _, _, _ = build([task(1)])
    calls = []

    class Client:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(completions=self)

        def create(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                content='```json\n{"priorities":["T1","T999"],"structure":"bad"}\n```'))])

    plan, error = generate_daily_plan(context, lambda: True, lambda: "fake", lambda: "fake", openai_cls=Client)
    assert not error and plan["priorities"] == ["T1"]
    assert "omitted" in plan["validation_warning"]
    assert calls[0]["response_format"] == {"type": "json_object"}
    assert '"period":"morning|afternoon' not in str(calls[0]["messages"])


def test_generator_valid_response_and_api_failure():
    context, _, _, _ = build([task(1)])
    calls = []

    class Client:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(completions=self)

        def create(self, **kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                    content='{"priorities":["T1"],"structure":[]}'))])
            raise OpenAIError("synthetic API failure")

    plan, error = generate_daily_plan(context, lambda: True, lambda: "fake", lambda: "fake", openai_cls=Client)
    assert not error and plan["priorities"] == ["T1"]
    assert "validation_warning" not in plan
    plan, error = generate_daily_plan(context, lambda: True, lambda: "fake", lambda: "fake", openai_cls=Client)
    assert plan is None and "failed" in error
    assert len(calls) == 2


def test_generator_unavailable_malformed_and_no_extra_calls():
    context, _, _, _ = build([task(1)])
    assert generate_daily_plan(context, lambda: False, lambda: "", lambda: "model")[0] is None
    calls = []

    class Client:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(completions=self)

        def create(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="invalid"))])

    result, error = generate_daily_plan(context, lambda: True, lambda: "fake", lambda: "fake", openai_cls=Client)
    assert result is None and "invalid" in error
    assert len(calls) == 1
    prompt = str(calls[0]["messages"])
    assert "Private task" not in prompt
    assert "Never make clinical decisions or create surgical cases" in prompt


def test_missing_or_empty_model_response_is_unusable():
    context, _, _, _ = build([task(1)])
    for text in ("", "[]", "{}", '{"priorities":[]}', '{"priorities":["T999"]}'):
        assert validate_daily_plan(text, context) is None


def test_context_truncation_does_not_hide_local_urgent_items():
    tasks = [task(i, due_date=DAY) for i in range(1, 120)]
    context, labels, items, _ = build(tasks)
    assert context["truncated_items"] == 19
    assert len(items) == len(labels) == 119
    assert len(context["items"]) == 100


def test_rule_based_plan_uses_all_local_items_and_recorded_priorities():
    tasks = [task(1, due_date=DAY, priority="high"),
             task(2, due_date=date(2026, 9, 7)),
             task(3, priority="high"),
             task(4, scheduled_date=DAY, scheduled_time=time(9))]
    reminders = [{"text": "Reminder", "remind_date": "2026-09-10"}]
    family = [{"title": "Commitment", "start_date": DAY, "start_time": time(9)}]
    _, _, items, conflicts = build(tasks, reminders, family)
    result = rule_based_daily_plan(DAY, items)
    ids = {item["ref"]: item for item in items}
    assert [ids[ref]["due"] for ref in result["priorities"][:2]] == ["2026-09-07", "2026-09-08"]
    assert ids[result["priorities"][2]]["priority"] == "high"
    assert result["structure"] == [] and result["deferred"] == [] and result["delegate"] == []
    assert any(item["kind"] == "reminder" for item in items)
    assert conflicts


def test_fallback_prioritizes_local_overdue_task_excluded_from_model_limit():
    tasks = [task(i, scheduled_date=DAY) for i in range(1, 101)]
    tasks.append(task(101, due_date=date(2026, 9, 7)))
    context, labels, items, _ = build(tasks)
    overdue_ref = next(ref for ref, label in labels.items() if label["id"] == 101)
    assert overdue_ref not in {item["ref"] for item in context["items"]}
    assert rule_based_daily_plan(DAY, items)["priorities"][0] == overdue_ref

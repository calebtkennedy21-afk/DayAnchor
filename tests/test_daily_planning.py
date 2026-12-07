import json
from datetime import date, time
from types import SimpleNamespace

from daily_planning import build_planning_context, generate_daily_plan, validate_daily_plan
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
    for modified in [
        {**valid, "priorities": ["T1", "T1"]},
        {**valid, "priorities": ["unknown"]},
        {**valid, "priorities": ["T2"]},
        {**valid, "flexible": ["T2"]},
        {**valid, "deferred": ["T3"]},
        {**valid, "structure": [{"period": "morning", "tasks": ["T3"]}]},
        {**valid, "structure": [{"period": "morning", "tasks": ["T2"]}]},
        {**valid, "structure": [{"period": "morning", "tasks": [{}]}]},
    ]:
        assert validate_daily_plan(json.dumps(modified), context) is None
    assert validate_daily_plan("{", context) is None


def test_oversized_or_repeated_structure_is_rejected():
    context, _, _, _ = build([task(i) for i in range(1, 5)])
    base = {"priorities": ["T1"], "flexible": [], "delegate": [], "deferred": []}
    for blocks in [
        [{"period": "morning", "tasks": ["T1", "T2", "T3", "T4"]}],
        [{"period": "morning", "tasks": ["T1"]}, {"period": "evening", "tasks": ["T1"]}],
    ]:
        assert validate_daily_plan(json.dumps({**base, "structure": blocks}), context) is None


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


def test_context_truncation_does_not_hide_local_urgent_items():
    tasks = [task(i, due_date=DAY) for i in range(1, 120)]
    context, labels, items, _ = build(tasks)
    assert context["truncated_items"] == 19
    assert len(items) == len(labels) == 119
    assert len(context["items"]) == 100

"""Privacy-minimized, review-only daily planning over existing records."""

import json
import re
from datetime import date, datetime, time, timedelta

from ai_workflows import OpenAI, OpenAIError
from scheduling_core import scheduled_date_range


def _date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except (ValueError, TypeError):
        return None


def _time(value):
    if isinstance(value, time):
        return value
    try:
        return time.fromisoformat(str(value))
    except (ValueError, TypeError):
        return None


def build_planning_context(day, workspace, tasks, reminders, family, goals, history, capacity_minutes=None):
    """Keep local labels separate from the metadata sent to the model."""
    local = {}
    items = []
    seen = set()
    active = [t for t in tasks if isinstance(t, dict) and str(t.get("status") or "").lower() != "completed" and t.get("id") is not None]
    active.sort(key=lambda t: (_date(t.get("due_date")) or date.max, 0 if t.get("priority") == "high" else 1, str(t.get("id"))))
    for task in active:
        identity = str(task["id"])
        if identity in seen:
            continue
        seen.add(identity)
        token = f"T{len(items) + 1}"
        local[token] = {"title": str(task.get("title") or "Untitled task"), "id": task["id"], "kind": "task"}
        start = _time(task.get("scheduled_time"))
        scheduled = day in scheduled_date_range(task)
        duration = task.get("scheduled_minutes")
        duration = duration if isinstance(duration, int) and not isinstance(duration, bool) and duration > 0 else None
        items.append({
            "ref": token, "kind": "task", "workspace": task.get("category") if task.get("category") in ("Clinic", "Personal") else "Unknown",
            "priority": task.get("priority") if task.get("priority") in ("high", "medium", "low") else None,
            "status": task.get("status") if task.get("status") in ("todo", "in_progress", "blocked") else "other",
            "due": _date(task.get("due_date")).isoformat() if _date(task.get("due_date")) else None,
            "fixed_today": scheduled, "start": start.isoformat(timespec="minutes") if scheduled and start else None,
            "duration_minutes": duration,
        })
    for reminder in reminders:
        if not isinstance(reminder, dict) or str(reminder.get("status") or "active").lower() != "active":
            continue
        due = _date(reminder.get("remind_date"))
        if due is None or due > day + timedelta(days=7):
            continue
        token = f"R{len([item for item in items if item['kind'] == 'reminder']) + 1}"
        local[token] = {"title": str(reminder.get("text") or "Reminder"), "kind": "reminder"}
        items.append({"ref": token, "kind": "reminder", "workspace": reminder.get("category") if reminder.get("category") in ("Clinic", "Personal", "Family") else "Unknown",
                      "due": due.isoformat(), "start": _time(reminder.get("remind_time")).isoformat(timespec="minutes") if _time(reminder.get("remind_time")) else None})
    for event in family:
        if not isinstance(event, dict) or str(event.get("status") or "planned").lower() in ("completed", "cancelled", "canceled"):
            continue
        start, end = _date(event.get("start_date")), _date(event.get("end_date")) or _date(event.get("start_date"))
        if not start or not end or end < day or start > day + timedelta(days=7):
            continue
        token = f"F{len([item for item in items if item['kind'] == 'family']) + 1}"
        local[token] = {"title": str(event.get("title") or "Family commitment"), "kind": "family"}
        items.append({"ref": token, "kind": "family", "workspace": "Family", "date": start.isoformat(),
                      "end_date": end.isoformat(), "fixed_today": start <= day <= end,
                      "start": _time(event.get("start_time")).isoformat(timespec="minutes") if _time(event.get("start_time")) else None,
                      "duration_minutes": None, "all_day": bool(event.get("all_day"))})
    conflicts = []
    fixed = [i for i in items if i.get("fixed_today") and i.get("start")]
    for index, first in enumerate(fixed):
        for second in fixed[index + 1:]:
            a, b = _time(first["start"]), _time(second["start"])
            a_min, b_min = a.hour * 60 + a.minute, b.hour * 60 + b.minute
            a_len, b_len = first.get("duration_minutes"), second.get("duration_minutes")
            if a_min == b_min or (a_len and b_len and a_min < b_min + b_len and b_min < a_min + a_len):
                conflicts.append([first["ref"], second["ref"]])
    model_items = sorted(
        items,
        key=lambda item: (
            0 if item.get("fixed_today") else 1 if item.get("due") and item["due"] <= (day + timedelta(days=7)).isoformat() else 2,
            item.get("due") or item.get("date") or "9999-12-31",
        ),
    )[:100]
    payload = {
        "date": day.isoformat(), "timezone": "America/Denver", "workspace": workspace["mode"],
        "workspace_source": workspace["source"], "confirmed_workday": workspace.get("confirmed_workday", "unknown"),
        "items": model_items,
        "conflicts": [pair for pair in conflicts if all(ref in {i["ref"] for i in model_items} for ref in pair)],
        "history": history, "active_goals_count": sum(1 for g in goals if isinstance(g, dict) and g.get("status", "active") == "active"),
        "truncated_items": max(0, len(items) - len(model_items)),
        "capacity": "unknown", "duration_missing_means_unknown": True,
        "configured_daily_capacity_target_minutes": capacity_minutes if isinstance(capacity_minutes, int) and not isinstance(capacity_minutes, bool) and capacity_minutes > 0 else None,
        "known_fixed_minutes": sum(item.get("duration_minutes") or 0 for item in items if item.get("fixed_today")),
        "fixed_duration_unknown": sum(1 for item in items if item.get("fixed_today") and not item.get("duration_minutes")),
    }
    return payload, local, items, conflicts


def _validate_daily_plan(text, context):
    if not isinstance(text, str):
        return None, False
    text = text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*\n?(.*?)\s*```", text, flags=re.IGNORECASE | re.DOTALL)
    if fenced:
        text = fenced.group(1)
    try:
        payload = json.loads(text)
    except (ValueError, TypeError):
        return None, False
    if not isinstance(payload, dict):
        return None, False
    allowed = {item["ref"] for item in context["items"] if item["kind"] == "task"}
    fixed_refs = {item["ref"] for item in context["items"] if item.get("fixed_today")}
    discarded = False

    def refs(values, forbidden=(), limit=None):
        nonlocal discarded
        if not isinstance(values, list):
            discarded = True
            return []
        cleaned = []
        for value in values:
            ref = value.strip().upper() if isinstance(value, str) else None
            if ref not in allowed or ref in forbidden or ref in cleaned or (limit is not None and len(cleaned) >= limit):
                discarded = True
                continue
            cleaned.append(ref)
        return cleaned

    if not any(field in payload for field in ("priorities", "flexible", "delegate", "deferred", "structure")):
        return None, False
    result = {}
    result["priorities"] = refs(payload.get("priorities", []), limit=3)
    result["flexible"] = refs(payload.get("flexible", []), fixed_refs)
    result["delegate"] = refs(payload.get("delegate", []), fixed_refs)
    result["deferred"] = refs(
        payload.get("deferred", []),
        fixed_refs | set(result["priorities"]) | set(result["flexible"]) | set(result["delegate"]),
    )
    blocks = payload.get("structure", [])
    if not isinstance(blocks, list):
        discarded = True
        blocks = []
    result["structure"] = []
    structured = set()
    for block in blocks:
        period = block.get("period") if isinstance(block, dict) else None
        period = period.strip().lower() if isinstance(period, str) else None
        if period not in ("morning", "afternoon", "evening", "flexible") or len(result["structure"]) >= 4:
            discarded = True
            continue
        block_refs = refs(block.get("tasks"), fixed_refs | set(result["deferred"]) | structured, 3 - len(structured))
        if block_refs:
            structured.update(block_refs)
            result["structure"].append({"period": period, "tasks": block_refs})
    if (allowed or discarded) and not any(result.values()):
        return None, discarded
    return result, discarded


def validate_daily_plan(text, context):
    return _validate_daily_plan(text, context)[0]


def rule_based_daily_plan(day, items):
    """Rank recorded tasks without assigning times, durations, or decisions."""
    tasks = [item for item in items if item["kind"] == "task"]

    def rank(item):
        due = item.get("due")
        urgency = 0 if due and due < day.isoformat() else 1 if due == day.isoformat() else 2
        priority = {"high": 0, "medium": 1, "low": 2}.get(item.get("priority"), 3)
        return urgency, priority, due or "9999-12-31", item["ref"]

    return {
        "priorities": [item["ref"] for item in sorted(tasks, key=rank)[:3]],
        "flexible": [], "delegate": [], "deferred": [], "structure": [],
    }


def generate_daily_plan(context, ai_enabled_fn, ai_api_key_fn, ai_model_name_fn, openai_cls=OpenAI):
    if not ai_enabled_fn():
        return None, "AI is not configured. Your responsibilities have not changed."
    if openai_cls is None:
        return None, "AI is unavailable. Your responsibilities have not changed."
    try:
        response = openai_cls(api_key=ai_api_key_fn()).chat.completions.create(
            model=ai_model_name_fn(), temperature=0.2, response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": (
                    "You are DayAnchor's daily planning assistant. Return recommendations only, never create, modify, "
                    "complete, reschedule or delegate records. Never make clinical decisions or create surgical cases. "
                    "All supplied records are anonymous metadata; do not infer people, details, durations or capacity. "
                    "Fixed items are immutable. Prefer urgent deadlines, maintain slack, and defer when workload is uncertain. "
                    "History is incomplete and absence is not evidence of non-completion."
                )},
                {"role": "user", "content": (
                    "Plan for this date and workspace using only supplied task references. Include at most three priorities. "
                    "Choose flexible and delegation candidates conservatively; delegation is a suggestion, not an assignment. "
                    "Use broad periods only and at most three distinct tasks across the structure; "
                    "do not assign times or estimates, never put deferred or fixed work in structure. "
                    "Return a JSON object with arrays priorities, flexible, delegate, deferred, and structure. "
                    "Use only task refs from the context; do not put fixed tasks in flexible, delegate, deferred, "
                    "or structure. A deferred task cannot be a priority, flexible, or a delegation candidate. "
                    "Each structure item has a period of exactly one of morning, afternoon, evening, flexible, "
                    "and a tasks array of task refs. Example: "
                    "{\"priorities\":[\"T1\"],\"flexible\":[],\"delegate\":[],\"deferred\":[],"
                    "\"structure\":[{\"period\":\"morning\",\"tasks\":[\"T1\"]}]}. "
                    "Use empty arrays where unsupported. Context:\n" + json.dumps(context)
                )},
            ],
        )
        choices = getattr(response, "choices", None) or []
        text = getattr(getattr(choices[0], "message", None), "content", "") if choices else ""
        plan, discarded = _validate_daily_plan(text, context)
        if plan is None:
            return None, "AI returned an invalid plan. Your responsibilities have not changed."
        if discarded:
            plan["validation_warning"] = "Some invalid or conflicting AI recommendations were omitted; review the remaining plan."
        return plan, ""
    except (OpenAIError, OSError, ValueError, TypeError, RuntimeError):
        return None, "AI planning failed. Your responsibilities have not changed."

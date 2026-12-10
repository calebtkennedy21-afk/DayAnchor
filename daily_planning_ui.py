"""Planner review UI; acceptance changes only session state."""

import json
from datetime import timedelta

import psycopg

import activity_history
from daily_planning import build_planning_context, rule_based_daily_plan
from overview_core import resolve_planner_workspace


def render_daily_plan(tasks, settings, goals, today, deps, st_module):
    st_module.markdown("### Intelligent daily plan")
    state = st_module.session_state
    if "daily_plan_selected_date" not in state:
        state["daily_plan_selected_date"] = state.get("daily_plan_date", today)
        state["daily_plan_date_is_selected"] = state["daily_plan_selected_date"] != today
    if not state.get("daily_plan_date_is_selected"):
        state["daily_plan_selected_date"] = today
    if state.get("daily_plan_date") != state["daily_plan_selected_date"]:
        state["daily_plan_date"] = state["daily_plan_selected_date"]

    def remember_date():
        state["daily_plan_selected_date"] = state["daily_plan_date"]
        state["daily_plan_date_is_selected"] = True

    day = st_module.date_input("Planning date", key="daily_plan_date", on_change=remember_date)
    schedule = st_module.session_state.get("planner_session_schedule")
    workspace = resolve_planner_workspace(
        st_module.session_state.get("planner_workspace_mode", "Auto"), day,
        schedule["clinic"] if schedule else None, schedule is not None,
        schedule["admin"] if schedule else None,
    )
    confirmed = resolve_planner_workspace(
        "Auto", day, schedule["clinic"] if schedule else None,
        schedule is not None, schedule["admin"] if schedule else None,
    )
    workspace["confirmed_workday"] = confirmed["mode"] if confirmed["source"] == "schedule" else "unknown"
    st_module.caption(f"{workspace['mode']} · {workspace['reason']} · America/Denver. Recommendations do not change your records.")
    family = deps["expand_family_schedule_items"](
        deps["normalize_family_schedule_items"](settings.get("family_schedule_items") or []),
        end_day=day, window_days=8,
    )
    reminders = deps["normalize_quick_reminders"](settings.get("quick_reminders") or [])
    signature = json.dumps(
        [day, workspace, tasks, reminders, family, goals, settings.get("schedule_daily_capacity_minutes")],
        default=str, sort_keys=True,
    )
    state_key = "daily_plan_proposal"
    if st_module.button("Generate daily plan", key="daily_plan_generate"):
        try:
            history_tasks, history_issues = deps["load_daily_history_sources"](day)
        except psycopg.Error:
            history = {"available": False, "reason": "History could not be loaded."}
            st_module.warning("Activity history could not be loaded. Planning continues without it.")
        else:
            entries = activity_history.build_daily_history(day, history_tasks, reminders, history_issues)
            history = {"available": True, "recorded_counts": {
                outcome: sum(1 for entry in entries if entry["outcome"] == outcome)
                for outcome in ("Completed", "Dismissed", "Resolved")
            }, "incomplete": True}
        context, labels, items, conflicts = build_planning_context(
            day, workspace, tasks, reminders, family, goals, history, settings.get("schedule_daily_capacity_minutes")
        )
        result, error = deps["generate_daily_plan"](context)
        fallback = bool(error) or result is None
        st_module.session_state["daily_plan_error"] = (
            (error or "AI planning returned no plan.") + " Showing a rule-based plan instead."
            if fallback else ""
        )
        st_module.session_state[state_key] = {
            "signature": signature, "context": context, "labels": labels,
            "items": items, "conflicts": conflicts,
            "plan": rule_based_daily_plan(day, items) if fallback else result,
            "source": "rule-based" if fallback else "AI", "accepted": False,
        }
        for key in ("daily_plan_primary", "daily_plan_flexible", "daily_plan_delegate", "daily_plan_deferred"):
            st_module.session_state.pop(key, None)
    if st_module.session_state.get("daily_plan_error"):
        st_module.warning(st_module.session_state["daily_plan_error"])
    proposal = st_module.session_state.get(state_key)
    if not proposal:
        st_module.caption("Generate on demand; no task, reminder, or schedule changes are made.")
        return
    if signature != proposal["signature"]:
        st_module.warning("The date, workspace, or responsibilities changed. Generate a fresh plan before accepting.")
        return
    labels, items, plan = proposal["labels"], proposal["items"], proposal["plan"]
    def label(ref):
        item = labels[ref]
        return f"{item['title']} (#{item['id']})" if item["kind"] == "task" else item["title"]

    source = proposal.get("source", "AI")
    st_module.caption(f"{source.capitalize()} plan · Recommendations are a draft until accepted; acceptance changes no records.")
    if plan.get("validation_warning"):
        st_module.warning(plan["validation_warning"])
    st_module.write(f"Overview: {len([i for i in items if i['kind'] == 'task'])} outstanding tasks; available time is unknown. History can be incomplete.")
    if source == "AI" and proposal["context"]["truncated_items"]:
        st_module.warning(f"{proposal['context']['truncated_items']} items were not sent to AI; review all deadlines below.")
    options = [i["ref"] for i in items if i["kind"] == "task"]
    selected = st_module.multiselect("Primary priorities (up to three)", options, default=plan["priorities"],
                                    format_func=label, key="daily_plan_primary", max_selections=3)
    adjustments = {"priorities": list(selected)}
    flexible_options = [i["ref"] for i in items if i["kind"] == "task" and not i.get("fixed_today")]
    for heading, key in (("Important and flexible", "flexible"), ("Possible delegation — not assigned", "delegate"),
                         ("Intentionally deferred", "deferred")):
        adjustments[key] = st_module.multiselect(
            heading, flexible_options, default=plan[key], format_func=label, key=f"daily_plan_{key}"
        )
    if proposal["accepted"] and adjustments != proposal.get("accepted_adjustments"):
        proposal["accepted"] = False
    if proposal["accepted"]:
        st_module.caption("Accepted for this session; no records were changed.")
    st_module.markdown("**Suggested daily structure — not scheduled**")
    for block in plan["structure"]:
        refs = [ref for ref in block["tasks"] if ref not in adjustments["deferred"]]
        st_module.write(f"{block['period'].title()}: " + (", ".join(label(ref) for ref in refs) or "Open"))
    if not plan["structure"]:
        st_module.caption("No blocks suggested.")
    st_module.markdown("**Fixed commitments**")
    fixed = [i for i in items if i.get("fixed_today")]
    for item in fixed:
        when = item.get("start") or "Time not set"
        minutes = f" · {item['duration_minutes']} min" if item.get("duration_minutes") else " · duration unknown"
        st_module.write(f"{label(item['ref'])} · {when}{minutes}")
    if not fixed:
        st_module.caption("No recorded fixed commitments for this date.")
    if proposal["conflicts"]:
        st_module.warning("Possible fixed-commitment conflicts: " + "; ".join(
            f"{label(a)} / {label(b)}" for a, b in proposal["conflicts"]
        ))
    if any(item.get("fixed_today") and not item.get("duration_minutes") for item in items):
        st_module.caption("Some commitment durations are unknown; additional conflicts may exist.")
    capacity = proposal["context"]["configured_daily_capacity_target_minutes"]
    st_module.caption(
        f"Known fixed time: {proposal['context']['known_fixed_minutes']} minutes"
        + (f" · configured daily capacity target: {capacity} minutes" if capacity else "")
        + ". Actual available time and missing durations are unknown."
    )
    if capacity and proposal["context"]["known_fixed_minutes"] > capacity:
        st_module.warning("Known scheduled time exceeds the configured capacity target; consider deferring flexible work.")
    st_module.markdown("**Must-do and urgent — all recorded items**")
    must_do = [i for i in items if i["kind"] == "task" and (
        (i.get("due") and i["due"] <= day.isoformat()) or i.get("priority") == "high" or i.get("status") == "blocked"
    )]
    for item in must_do:
        st_module.write(label(item["ref"]))
    if not must_do:
        st_module.caption("No recorded overdue, due-today, high-priority, or blocked tasks.")
    st_module.markdown("**Upcoming deadlines and risks**")
    urgent = [i for i in items if i.get("due") and i["due"] <= (day + timedelta(days=7)).isoformat()]
    for item in urgent:
        st_module.write(f"{label(item['ref'])} · due {item['due']}" + (" · overdue" if item["due"] < day.isoformat() else ""))
    if not urgent:
        st_module.caption("No recorded task or reminder deadlines in the next seven days.")
    for item in items:
        if item["kind"] == "task" and (item.get("priority") == "high" or item.get("status") == "blocked") and item not in urgent:
            st_module.write(f"{label(item['ref'])} · " + ("blocked" if item.get("status") == "blocked" else "high priority"))
        if item["kind"] == "family" and not item.get("fixed_today"):
            st_module.write(f"{label(item['ref'])} · family commitment {item['date']}")
    if st_module.button("Accept reviewed plan", key="daily_plan_accept"):
        if set(selected) & set(adjustments["deferred"]):
            st_module.error("A priority cannot also be deferred. Adjust the priorities or regenerate the plan.")
        elif set(adjustments["flexible"]) & set(adjustments["deferred"]):
            st_module.error("A task cannot be both flexible and deferred. Adjust the recommendations.")
        elif set(adjustments["delegate"]) & set(adjustments["deferred"]):
            st_module.error("A task cannot be both a delegation candidate and deferred. Adjust the recommendations.")
        else:
            proposal["accepted"] = True
            proposal["accepted_adjustments"] = adjustments
            st_module.success("Plan accepted for this session. Existing records and schedules were not changed.")

e# DayAnchor
Daily task app for personal and clinic responsibilities.

## Current State

The Planner workspace offers Auto, Clinical, and Personal views and a daily
overview. Auto stays balanced until the recurring work schedule is confirmed
for the current session; confirmation does not change saved settings.
Daily Activity History shows retained completed tasks, dismissed quick reminders,
and resolved clinical issues by Mountain date. Recurring task occurrences remain
separate tasks. Older date-only completions and clinical issues have no recorded
time; deleted or reopened records, reminders without dismissal timestamps, and
alert acknowledgements may not be retained. History deduplicates by existing
record ID; separately created duplicate occurrences cannot be reliably linked.
Clinical issue details and surgical cases are excluded. Session-only history
lasts only for the current session.

The app now supports Postgres persistence using Railway-provided URL environment variables.
If no database URL is found, the app falls back to session memory.

Current capabilities include:

- Multi-page navigation: Overview, Personal, Clinic, Schedule, AI, Analytics, Notifications, Daily Review, Settings.
- Task capture with lane, priority, and due date.
- Smart quick capture now supports natural-language commands (for example: `tomorrow 9am high clinic call PT`) with confidence-based parsing.
- Optional scheduling with date, time, and estimated duration.
- Optional quick-capture autopilot can auto-place unscheduled high-priority tasks into the next open planning slot.
- Upcoming schedule panel for planned work blocks.
- Planner's daily overview shows active quick reminders grouped as overdue, due today, upcoming, or no date; reminders continue to use existing records and are managed in Notifications.
- Sidebar data controls for DB health and one-click sample task seeding.
- AI Planner panel to generate a prioritized daily plan from your current tasks.
- One-click `Add Suggested Tasks` action to insert AI-generated tasks into your board.
- Sidebar view controls for search and filtering by category, priority, status, and schedule state.
- Expanded workflow statuses: Todo, In Progress, Blocked, Completed.
- Inline task editing and rescheduling directly from each task card.
- Recurring tasks (daily/weekly) with automatic next-instance creation when completed.
- Schedule Timeline panel with a configurable day window.
- AI `Auto-Schedule Tasks` flow with one-click apply for schedule updates.
- Notifications page with alert-focused task triage (overdue, blocked, unscheduled high priority, due tomorrow).
- Notification task cards combine overlapping alert reasons so each task appears once while keeping its task actions.
- Notifications page now includes Telegram alert controls with test send, manual alert check, and history reset.
- Daily Review page with AI-generated end-of-day recap and tomorrow draft plan.
- Daily Review page now includes a generic Clinic Day Closeout Checklist with per-day completion tracking (independent from task status).
- Morning Ritual and Daily Review trend tracking now use Monday-Sunday week buckets (reset each Monday) with saved week-over-week and month-level productivity comparisons.
- MA Lead page now includes a Weekly Metrics Dashboard with saved week-by-week KPI snapshots and editable targets.
- MA Lead page now includes a 30-Day Rollout Checklist tracker with editable template, rollout start date, and per-day completion logs.
- MA Lead page now includes a full Biweekly Check-ins tab with due queue, check-in capture, follow-up action tracking, trend snapshots, and leadership summary export.
- Settings page with persistent defaults (category, priority, duration, schedule time,\timeline window).
- Settings now includes a Feature Flags section so optional/experimental surfaces can be enabled or disabled without code changes.
- Settings now includes Quick Capture Automation controls (smart parse toggle, confidence threshold, and auto-schedule guardrails).
- Optional diagnostics panel is available via Feature Flags and shows render-time timings for key app sections.
- MA Lead advanced sections now load one selected advanced section at a time to reduce render overhead.

## Intelligent daily plan

On Planner, select a planning date and workspace, then choose **Generate daily
plan**. Auto uses the recurring clinic schedule only after session confirmation.
The date defaults to the current Mountain date and follows it until you choose
a date; a chosen date stays selected for the session.
Review the suggested priorities and broad time-of-day structure; adjust up to
three priorities, flexible work, delegation candidates, and deferrals, then
accept the plan for the current session. Acceptance does
not create, reschedule, delegate, complete, or delete records. Fixed
commitments and recorded conflicts remain visible, along with all overdue,
due-today, high-priority, and blocked tasks.

The existing AI model receives only anonymized references and structured
metadata: workspace, date, deadlines, recorded times and durations, active
reminders, family commitments, activity-history counts, goal count, and the
configured capacity target. Task titles, descriptions, family names, notes,
and clinical details stay local. Brain dump tasks and reminders appear through
their existing saved destinations. Up to 100 relevant items are sent to the
model; all local deadline and urgency warnings remain visible. Missing activity
history, durations, and actual availability are not inferred. Confirmed workday
context does not imply a work shift or hours. Plans are session-only and are
not generated on navigation or reruns.

If AI is unavailable or its output is unusable, a labeled rule-based draft
prioritizes recorded overdue and due-today tasks, then explicit priorities.
The same review shows recorded reminders, commitments, and known conflicts.
It does not invent time blocks or change records. Invalid individual AI
recommendations are omitted with a warning.

## Brain Dump review

Capture lines or a paragraph, then choose **Analyze inbox with AI**. Review the
proposed tasks, reminders, notes, and ideas by workspace and type before
applying them. Edit the title, workspace, type, priority, date, and time in
review. Uncertain suggestions and possible duplicates are unchecked. Text not
covered by accepted source excerpts remains in the inbox. The complete original
is available under **Original brain dumps and final review**. When accepted
excerpts cover all text, review the original there for omissions and add any
remaining content without repeating accepted items.

Relative dates are interpreted using the current Mountain date. Unclear dates,
times, and priorities need confirmation; tasks without a specified date stay
undated. Medium is the existing neutral task priority. Family reminders and
notes use their existing destinations; Family tasks are stored in Personal
with a Family label, as before. Ideas are saved to the corresponding existing notes. Reminders without
the date and time needed for an alert do not acquire an invented alert time.

Duplicate checks compare up to 60 open task titles locally and also flag
repeated suggestions; they do not merge or modify existing records. Repeated
identical captures already in the inbox, or captured in the last five minutes,
are blocked. Similarity checks may miss or incorrectly flag matches. AI sees
the captured text but not existing task titles or shared AI history; do not
include patient-identifying information in a brain dump.

AI analyzes at most 30 inbox entries and returns at most 30 suggestions per
run. Invalid or incomplete results leave the relevant original in the inbox.
If AI is not configured, the basic line parser provides suggestions that
require review. If an AI call fails, the original thoughts remain in the inbox.
Capture and application failures retain the draft
or original inbox item; a configured database outage is reported rather than
claiming a durable save. With no database configured, the existing
session-only mode still applies. AI never creates or modifies surgical cases.

## Run

```bash
streamlit run streamlit_app.py
```

## Notes

- Postgres URL env var priority: `DATABASE_URL`, then `DATABASE_PUBLIC_URL`.
- Connection behavior: the app tries both URLs and uses the first one that connects.
- No additional SSL env var is required; the app defaults to `sslmode=require` if omitted.
- Table creation is automatic on startup (`tasks`).
- Sidebar now shows detected DB variable names and health state for quick troubleshooting.
- AI is enabled by setting `OPENAI_API_KEY`.
- Optional model override: `OPENAI_MODEL` (default: `gpt-4o-mini`).
- Telegram alerts are enabled with `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` (or chat ID can be saved in Settings).
- Optional app deep-link env var for Telegram buttons: `DAYANCHOR_APP_URL`.

## Telegram Alerts (Phone Notifications)

DayAnchor can send Telegram notifications for:

- Upcoming scheduled tasks (default offsets: 60, 15, and 0 minutes).
- Quick reminders at due time with follow-up reminder nudges.
- Morning Ritual and Daily Review prompts at configured times.
- Critical escalation for high-priority clinic tasks that stay open past due.

Setup:

1. Set `TELEGRAM_BOT_TOKEN` in your deployment environment.
2. Set `TELEGRAM_CHAT_ID` in env, or save chat ID in **Settings -> Telegram Notification Channel**.
3. Configure quiet hours, ritual/review times, and check interval in Settings.
4. Use **Notifications -> Telegram Alerts -> Send test message** to validate delivery.

Notes:

- The background scheduler is the only automatic Telegram alert checker, so alerts can continue while nobody is viewing the Streamlit app. Manual test messages and manual alert checks remain available in Notifications.
- Set `ALERT_SCHEDULER_ENABLED=false` to disable it, or adjust `ALERT_SCHEDULER_INTERVAL_SECONDS` (default: 60).
- Scheduled task rollover is a separate opt-in: set `ALERT_SCHEDULER_ROLLOVER_ENABLED=true` to allow the background scheduler to roll overdue scheduled tasks forward. It is disabled by default.
- Telegram inbound commands are a separate opt-in: set `TELEGRAM_INBOUND_COMMANDS_ENABLED=true` to poll and process replies. It is disabled by default; outbound alerts continue to use the Telegram Alerts setting.
- The scheduler requires the same Postgres `DATABASE_URL` or `DATABASE_PUBLIC_URL` and Telegram variables as the app.
- Telegram alerts are enabled when either the saved Settings toggle or `TELEGRAM_ALERTS_ENABLED` is true; setting the environment variable to false does not override an enabled saved toggle.

## Railway Troubleshooting

If the app shows `Detected DB vars: none`, the variables are not reaching the running web service container.

1. Open your **web app service** in Railway (not only the Postgres service).
2. In **Variables**, set one of:
	- `DATABASE_URL=${{Postgres.DATABASE_URL}}`
	- `DATABASE_PUBLIC_URL=${{Postgres.DATABASE_PUBLIC_URL}}`
3. Save and **redeploy** the web app service.
4. Confirm sidebar now shows detected vars and connected DB health.

## Build Roadmap: Make DayAnchor Your Only Productivity App

Concrete execution backlog: see [SPRINT_BACKLOG.md](SPRINT_BACKLOG.md) for ticket-level plan, priorities, estimates, and acceptance criteria.

This is the practical 6-step build order, mapped to this codebase with clear deliverables.

### Milestone 1: Universal Inbox + Smart Parse

Goal: capture any task in one input, from any page.

Implementation targets:
- `app_bootstrap.py`: extend the global quick command bar with a single natural-language input.
- `streamlit_app.py`: add parser helper for patterns like `tomorrow 9am high clinic call PT`.
- `data_access.py`: keep write path through existing `add_task` contract.

Acceptance criteria:
- Can type one-line input and auto-populate title/category/priority/due/schedule when present.
- Works from all major pages without navigation.
- Falls back safely if parser confidence is low.

### Milestone 2: Daily Command Center (Default Landing)

Goal: one screen answers "what matters now" for personal + clinic.

Implementation targets:
- `app_bootstrap.py`: set default page to a command-center-first view.
- `overview_core.py`: add ranked action list (`now`, `today`, `risk`).
- `page_sections.py`: render top-3 personal, top-3 clinic, conflicts, and follow-ups.

Acceptance criteria:
- Home screen loads with top priorities and risks in under 2 seconds on normal datasets.
- Shows schedule conflicts and overdue blockers prominently.

### Milestone 3: Focus Block Execution Mode

Goal: execution loop with minimal UI noise and clear end-of-block outcomes.

Implementation targets:
- `app_bootstrap.py`: add `Start Focus Block` entrypoint and active block banner.
- `streamlit_app.py`: session + DB persistence for block start/end and outcome (`done`, `partial`, `blocked`).
- `analytics` page section: include focus completion metrics.

Acceptance criteria:
- Start/stop a 25/50/90-minute block against any task.
- Ending a block updates task status/progress note in one click.

### Milestone 4: Clinic Workflow Automation

Goal: reduce manual follow-up creation after clinic/case events.

Implementation targets:
- `page_sections.py` surgical workflows: add automation rules UI.
- `streamlit_app.py`: rule engine for case status transitions (for example completed case -> protocol/doc/follow-up tasks).
- `data_access.py`: idempotent task generation guards (no duplicate automation tasks).

Acceptance criteria:
- Changing case status can auto-create configured follow-up tasks.
- Rules can be toggled on/off per automation type.

### Milestone 5: Weekly Review + Recommendations

Goal: close the loop with insights and next-week adjustments.

Implementation targets:
- `overview_core.py`: compute weekly completion, carry-over, blocked trend, lane balance.
- `page_sections.py`: weekly review panel with auto-generated recommendations.
- `streamlit_app.py`: persist weekly snapshots for trend history.

Acceptance criteria:
- Weekly review shows key metrics plus top 3 recommendations.
- Can mark recommendations as accepted and apply selected changes.

### Milestone 6: Mobile Quick Actions + Reminder Reliability

Goal: make capture and completion viable on-the-go.

Implementation targets:
- `app_bootstrap.py` + `page_renderers.py`: mobile-first quick action strip (capture, done, focus start, close day).
- `streamlit_app.py`: reminder escalation rules for critical clinic tasks.
- `README.md`: deployment guidance for home-screen bookmark/PWA-like behavior.

Acceptance criteria:
- Mobile viewport supports one-tap capture and one-tap complete.
- Critical reminders escalate visually by urgency and due window.

## Suggested Delivery Plan

- Week 1: Milestone 1 and Milestone 2
- Week 2: Milestone 3 and Milestone 4
- Week 3: Milestone 5 and Milestone 6

## Definition of Done (Global)

- `PYTHONPATH=. pytest -q` passes.
- No new diagnostics errors in touched files.
- Every milestone includes one short "how to use" note in this README.

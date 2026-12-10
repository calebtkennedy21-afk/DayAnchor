# DayAnchor Sprint Backlog

Owner: DayAnchor Team  
Date: 2026-07-07  
Primary objective: Improve app speed and maintainability immediately by shipping architecture split and feature flags first.

## UX-04B.1 Intelligent Daily Planner production correction

Baseline: production `270a5c2`; authorized freeze exception. The example
period in the AI prompt was a pipe-separated string rejected by the validator.
Fenced JSON, omitted arrays, and one invalid optional recommendation could also
invalidate the whole response. These failure paths were reproduced with
synthetic responses; the actual production response is unavailable, so its
specific cause and real-model behavior remain unverified.

- Request JSON with a valid period example and validate individual task refs,
  limits, fixed commitments and conflicts. Keep safe recommendations while
  warning about rejected ones; unusable responses and unavailable AI produce a
  labeled rule-based draft from local records, without further model calls or
  record changes.
- Preserve deliberately chosen session dates; an untouched default follows the
  current Mountain date. The selected date drives the planning context.
  Existing sessions predating selection tracking may retain their prior date.
- The draft shows recorded deadlines, reminders, commitments and known
  conflicts, without inventing schedules or durations. Family occurrences
  include the full seven-day lookahead. Surgical case management stays manual.
- Validation: the complete offline regression suite passed 201 tests.
  Real-model behavior remains unverified and will be evaluated during normal
  production use. The original production rejection cause remains unconfirmed.
- No paid model call or schema change was made. Release `57a0ec3` deployed
  successfully to production; the application root and Streamlit health
  endpoint returned HTTP 200, with health reporting `ok`.

## UX-04B Intelligent Daily Planning (initial implementation history)

Baseline: production `origin/main` at `ea79f08`. The existing AI workbench
generated free-text plans from a task snapshot and offered to create suggested
tasks; it did not use the Planner's chosen workspace or a planning date, and
did not include reminders, family commitments, activity history, or workload
information. The legacy workbench and daily overview remain available.

- Planner now provides on-demand, structured, review-only daily planning for a
  selected Mountain date and workspace. It uses session-confirmed workday
  context, outstanding tasks (including accepted brain dump tasks), active
  upcoming/overdue reminders, family occurrences, history outcome counts,
  active goal count, and the existing daily capacity target.
- The model receives anonymous references and structured metadata, never task
  titles, descriptions, family names, clinical notes, or surgical case data.
  Up to three priorities and three structured tasks are suggested, and all
  local urgent items and recorded conflicts remain visible. No AI action writes,
  schedules, delegates, completes, deletes, or creates any record.
- Acceptance and primary-priority adjustments are session-only. Actual free
  time, unrecorded durations, activity-history completeness, and work hours
  remain unknown. Unknown-duration conflicts may not be detected; up to 100
  items are sent to the model, with any truncation shown. Delegation is a
  suggestion only. Full semantic interpretation of anonymized titles and
  durable or automatically applied plans require separate design approval.
- Real-model quality is unverified; no paid AI calls or production changes were
  made. Surgical case management, authentication, and notification/scheduler
  behavior remain unchanged.
- Validation: 38 focused Planner, history, and daily-plan tests passed; the
  complete regression suite passed 191 tests. No persistence path was changed.

## UX-04A Final Release Corrections (2026-12-07)

- Accepted source excerpts are removed from the unprocessed text, while the
  complete original remains available in the original-review section. When
  excerpts cover the entire input, the original stays flagged for final review
  so omitted content can be returned to the inbox without repeating accepted
  tasks. Invalid and overlapping excerpts are rejected.
- Legacy Family task conversion again writes a Personal task with the Family
  label, preserving the existing task destinations.
- A new local-only PostgreSQL 16 instance was initialized using installed
  binaries, a private Unix socket, and synthetic records. Actual database
  checks passed for task-and-inbox commit, failures of each write, rollback,
  retry, concurrent acceptance and stale replay, and existing record retention.
  The disposable instance and its data were removed; the unidentified system
  cluster was not started or modified.
- **Production verification (2026-12-07):** remote `main` and the successful
  Railway DayAnchor deployment both point to `ea79f08`. The application root
  and Streamlit health endpoint returned HTTP 200; health returned `ok`.
  `ALERT_SCHEDULER_ENABLED=true` remains configured, and the deployed startup
  script launches the scheduler when enabled. Runtime process verification
  was unavailable because Railway SSH did not accept the available key.
- The complete regression suite passed 181 tests, including the final
  correction regressions; the separate disposable PostgreSQL integration
  check passed. Real-model classification quality remains subject to normal
  user acceptance testing. No production settings were changed.

## UX-04A Intelligent Brain Dump (initial implementation history)

Production baseline: `origin/main` at `a1e878d`. The existing parser assigned
unrecognized lines to the default category (normally Personal), while the AI
prompt requested exactly one result per line and the review did not edit the
workspace. The capture inbox remains the existing settings-backed store.

- AI may propose multiple sourced tasks, reminders, notes, or ideas per
  paragraph. Review supports destination and metadata corrections, grouped
  suggestions, explicit uncertainty, and local possible-duplicate warnings.
- Existing task titles and shared event history are not sent as generalized AI
  context. The captured text itself is sent to the configured existing AI
  model. Surgical case recording remains manual.
- Saves use existing tables and a single Postgres transaction for tasks and
  inbox changes, with stale-update rejection. The no-database session mode
  remains available. Identical recent captures and repeated proposals are
  guarded, but similarity checks do not guarantee global deduplication.
- Tasks do not support a Family category. The final correction restores Family
  task conversion to Personal with a Family label; no new schema was added.
  Reminders lacking a date or time remain unscheduled, and ideas use existing
  notes. Ambiguous dates cannot be assigned a guessed day.
- Remaining limitations: only 30 entries/suggestions are handled per AI run;
  AI can miss implied responsibilities, and similarity detection only checks
  up to 60 open task titles. Named dates without a year and vague periods such
  as "next week" require a user-selected date. Live-model quality remains
  subject to user acceptance testing; the later PostgreSQL integration and
  production checks are recorded above.
- Validation: 21 focused brain dump tests passed; the complete offline
  regression suite passed 174 tests. AI responses and database transaction
  failures were simulated, with no paid AI calls or live database writes.
- **Initial release-readiness check (2026-12-07; resolved above):** A synthetic
  UI reproduction showed that when AI omits part of a paragraph and the user
  accepts the returned suggestion, the original is marked converted and no
  longer appears in the inbox. It remains in settings, but is not accessible
  through the inbox UI. A pre-existing Family inbox entry also cannot use its
  former Task conversion: the new validation rejects it instead of storing a
  Personal task with the Family label.
- At the initial check, no disposable local PostgreSQL instance was available: the installed
  PostgreSQL 16 cluster was stopped and its data ownership/purpose was not
  established. The existing simulated transaction tests passed, but they do
  not verify actual PostgreSQL rollback, locking, or concurrent/repeated
  writes. The later authorized disposable instance verified persistence as
  recorded above.
- Readiness checks: 45 focused brain dump and notification/scheduler tests
  passed. Four additional offline reproductions confirmed the two issues above
  and that unreturned entries and over-limit results remain unprocessed.
  Surgical-case writes are not exposed by the brain dump decision types.

## UX-03A/UX-03B Focused Reliability Release (2026-12-05)

Baseline: production `origin/main` at `3200dc9`. UX-03A was committed as
`fb66fae` and verified on remote `main` and in the successful Railway
production deployment on 2026-12-06. The web root and Streamlit health
endpoint returned HTTP 200.

- **Reminder visibility — implemented:** the Planner's daily overview returned
  before rendering the existing reminder inbox, leaving reminders only in
  collapsed overview details and Notifications. It now displays existing active
  reminders grouped as overdue, due today, upcoming, or undated. It does not
  create or alter reminder records.
- **Overview notes — implemented for reproduced navigation loss:** Streamlit
  removes widget-bound state when a page is no longer rendered. Unsaved note
  drafts were lost when navigating away and returning; saved notes remained
  available in the offline reproduction. Drafts now persist in session state
  across page changes and remain saveable/resettable as before.
- **UX-03A notification inspection:** Railway's variable JSON is a flat
  key/value object; the earlier report that the relevant variables were absent
  was incorrect. Production has `ALERT_SCHEDULER_ENABLED=false` and
  `TELEGRAM_ALERTS_ENABLED=false`, while the saved Telegram alert preference is
  enabled and credentials are present. Either enablement source being true is
  sufficient for Telegram; the disabled scheduler prevents background checks.
- **Validation:** the focused Planner module passed 20 tests; the complete
  regression suite passed 152 tests. Regressions cover reminder
  grouping/rendering and note-draft navigation.

## UX-03B Scheduler and Telegram Safety Correction (2026-12-06)

Production behavior traced to `alert_scheduler.run_once`: task rollover runs
before the Telegram-enabled check and defaults on through `autopilot` settings.
With Telegram enabled and bot credentials present, the worker also polls and
processes inbound commands. Existing controls do not independently enable
outbound reminders while keeping both behaviors off.

- **Deployed as `e094400`:** outbound alert
  dispatch remains controlled by existing Telegram settings. Background task
  rollover now additionally requires `ALERT_SCHEDULER_ROLLOVER_ENABLED=true`;
  Telegram inbound command polling requires
  `TELEGRAM_INBOUND_COMMANDS_ENABLED=true`. Both are opt-in and default off.
- Existing per-alert history keys suppress repeats after successful sends.
  The web app and scheduler still have no atomic cross-process send claim, so
  simultaneous checks can race and duplicate a notification. Closing that
  race would require a separate durable coordination change and is not included.
- **Validation:** focused scheduler and Telegram-history tests passed (11);
  the complete regression suite passed (156).

## UX-03C Single Automatic Notification Path (2026-12-06)

- Implemented on `ux-03c-single-dispatch`: app rerenders no longer dispatch
  Telegram alerts automatically. The background scheduler is the sole
  automatic path; manual test messages and manual alert checks are retained.
- Scheduler activation and live delivery validation remain pending deployment.
  A manual alert check can still overlap the scheduler; existing history does
  not provide an atomic cross-process send claim.
- **Validation:** focused navigation, notification, scheduler and Telegram
  tests passed (25); the complete regression suite passed (159).

## Future consideration: Daily Activity History

- Retain history for deleted or reopened items and alert acknowledgements; older
  records or reminders without dismissal timestamps cannot be reconstructed.
- Preserve reliable occurrence identity to prevent and detect separately
  created duplicates; the current view deduplicates only existing record IDs.
- Record precise completion times where only a date is currently retained.
- Consider durable session-fallback history without exposing clinical details or
  surgical cases. Any schema or infrastructure change requires separate approval.

## Sprint 0 (ASAP, 3-5 days)

Goal: Reduce render overhead and unblock modular development in parallel.

### Ticket S0-1: Add centralized feature-flag model
- Priority: P0
- Estimate: 0.5 day
- Files:
  - streamlit_app.py
  - app_bootstrap.py
  - settings_serialization.py
- Scope:
  - Add app settings keys for feature flags under a single namespace.
  - Create helper functions for reading defaults and checking enabled state.
  - Move existing ad-hoc hidden surfaces to the flag helper.
- Acceptance criteria:
  - All gated views read from one feature-flag helper.
  - Flags are persisted in app settings.
  - Existing hidden dashboard behavior is preserved via flag default false.

### Ticket S0-2: Build Feature Flags settings panel
- Priority: P0
- Estimate: 0.5 day
- Files:
  - streamlit_app.py
  - page_sections.py
- Scope:
  - Add Feature Flags section in Settings with toggles and short descriptions.
  - Include reset-to-default action for flags.
- Acceptance criteria:
  - Flags can be changed without code edits.
  - Changes persist after reload and restart.
  - Clear messaging for experimental versus stable flags.

### Ticket S0-3: Add render-time diagnostics (quick perf visibility)
- Priority: P0
- Estimate: 1 day
- Files:
  - streamlit_app.py
  - app_bootstrap.py
- Scope:
  - Add lightweight timing decorator/context helper for major panels.
  - Add optional diagnostics panel showing top slow sections for current run.
- Acceptance criteria:
  - Can see top 5 slow sections with elapsed ms.
  - Diagnostics can be toggled off.
  - No impact on normal UI behavior.

### Ticket S0-4: Lazy-load advanced tabs
- Priority: P0
- Estimate: 1 day
- Files:
  - streamlit_app.py
  - page_sections.py
- Scope:
  - Avoid heavy data loads and expensive transforms for tabs not currently viewed.
  - Defer expensive AI calls until user action.
- Acceptance criteria:
  - Initial page load time improves versus baseline.
  - Hidden/closed advanced tabs do not trigger expensive work.

### Ticket S0-5: Baseline perf benchmark and regression budget
- Priority: P1
- Estimate: 0.5 day
- Files:
  - README.md
  - SPRINT_BACKLOG.md
- Scope:
  - Define baseline measures: cold start, overview render, MA Lead render.
  - Add target budget for each path.
- Acceptance criteria:
  - Performance budget documented.
  - Team can compare before/after on each sprint.

## Sprint 1 (Week 1)

Goal: Begin architecture split with minimal behavior change.

### Ticket S1-1: Create feature package structure and context contracts
- Priority: P0
- Estimate: 1 day
- New files:
  - features/__init__.py
  - features/common.py
  - features/types.py
- Scope:
  - Define shared context contract and dependency injection pattern.
  - Add thin adapters to existing functions.
- Acceptance criteria:
  - New package compiles and is imported by app entrypoint.
  - No functional changes visible to users.

### Ticket S1-2: Extract MA Lead module from streamlit_app.py
- Priority: P0
- Estimate: 2 days
- Files:
  - streamlit_app.py
  - features/ma_lead/panel.py (new)
  - features/ma_lead/services.py (new)
- Scope:
  - Move rendering and helpers for MA Lead to dedicated module.
  - Keep public function signature stable.
- Acceptance criteria:
  - MA Lead page behavior unchanged.
  - Streamlit app file line count reduced significantly.
  - Existing related tests still pass.

### Ticket S1-3: Extract Family Schedule module
- Priority: P1
- Estimate: 1.5 days
- Files:
  - streamlit_app.py
  - features/family/panel.py (new)
  - family_goals_core.py
- Scope:
  - Move family schedule rendering and non-core helper logic to module.
- Acceptance criteria:
  - Family page parity maintained.
  - No new diagnostics errors.

### Ticket S1-4: Extract Daily Review + Morning Ritual module
- Priority: P1
- Estimate: 1.5 days
- Files:
  - streamlit_app.py
  - features/review/panel.py (new)
  - ai_workflows.py
- Scope:
  - Move review-related rendering logic into cohesive module.
- Acceptance criteria:
  - Daily Review and Morning Ritual features unchanged.
  - Existing trend calculations still match current outputs.

## Sprint 2 (Week 2)

Goal: Finish split for highest-impact sections and harden with tests.

### Ticket S2-1: Extract Analytics + Notifications modules
- Priority: P1
- Estimate: 1.5 days
- Files:
  - streamlit_app.py
  - features/analytics/panel.py (new)
  - features/notifications/panel.py (new)
- Acceptance criteria:
  - Page parity maintained.
  - Entry file keeps only orchestration logic.

### Ticket S2-2: Add integration tests for feature flags and tab gating
- Priority: P0
- Estimate: 1 day
- Files:
  - tests/test_feature_flags.py (new)
  - tests/test_app_bootstrap.py (new)
- Scope:
  - Validate default flags, persistence, and conditional rendering rules.
- Acceptance criteria:
  - Tests fail if a hidden feature is accidentally rendered.
  - Flag persistence is verified across load/save flows.

### Ticket S2-3: Add snapshot-style tests for normalized settings contracts
- Priority: P1
- Estimate: 1 day
- Files:
  - tests/test_settings_serialization.py
  - tests/test_overview_core.py
- Scope:
  - Guard against accidental schema drift in app settings.
- Acceptance criteria:
  - Settings normalize deterministically.
  - Backward compatibility for existing keys is maintained.

### Ticket S2-4: Remove dead/duplicated helper paths after extraction
- Priority: P2
- Estimate: 0.5 day
- Files:
  - streamlit_app.py
  - page_sections.py
- Acceptance criteria:
  - No duplicate helpers across old and new modules.
  - Lint and tests remain clean.

## Backlog (Next Up After Sprint 2)

### Ticket B1: DB migration framework (Alembic)
- Priority: P1
- Estimate: 2 days
- Rationale: Safe schema evolution for growing persistence model.

### Ticket B2: Universal Inbox natural-language parser
- Priority: P1
- Estimate: 2-3 days
- Rationale: Biggest product UX gain for rapid capture.

### Ticket B3: Clinic automation rules engine
- Priority: P1
- Estimate: 3 days
- Rationale: Reduce manual follow-up creation and missed work.

### Ticket B4: SLA-style alerting layer
- Priority: P2
- Estimate: 2 days
- Rationale: Earlier warning on operational risks.

## Definition of Done (for each ticket)
- Behavior parity preserved unless explicitly changed in acceptance criteria.
- No new diagnostics errors in touched files.
- Tests updated for every new setting, flag, or module contract.
- README updated when user-visible controls are added.

## Execution Notes
- Start with Sprint 0 immediately to capture quick performance wins while refactor starts.
- Keep each extraction PR small and reversible.
- Prefer no schema/data changes during module extraction; isolate risk.

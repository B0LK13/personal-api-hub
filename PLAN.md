# Implementation Plan: Filling the Empty Task Fields

## Context

The dashboard now renders task cards with name, status, priority, category, phase, due date, updated timestamp, note preview and GitHub issue reference. A quick audit of `~/vibe_coding.db` shows that many of those fields are still empty for most records:

| Field | Empty count | Notes |
|-------|-------------|-------|
| `due_date` | 205 / 205 | Almost every task has no due date. |
| `github_issue` | 205 / 205 | Almost every task has no linked issue. |
| `phase` | 128 / 205 | Most tasks are still at phase 0. |
| `category` | 2 / 205 | Mostly populated already. |
| `notes` | 1 / 205 | Mostly populated already. |

This makes the dashboard less useful than it could be: we cannot see what is urgent, what is blocked on a GitHub issue, or how far along a task really is.

## Goal

Make the empty fields valuable by:

1. Letting a user edit them quickly from the dashboard.
2. Automatically enriching them where we can infer the value from existing data.
3. Rendering the enriched data in a more actionable way.

We should do this without changing the existing dashboard’s architecture: keep the Python server, SQLite database and embedded-JS dashboard. No new frontend framework.

## Proposed implementation

### Phase 1 — Mutable task API

Add a small RESTful task resource on top of the existing SQLite access patterns.

- `GET /tasks/{id}` — return one task record.
- `PATCH /tasks/{id}` — update any subset of `name`, `status`, `category`, `priority`, `notes`, `phase`, `due_date`, `github_issue`, `project_id`.
- `POST /tasks` — create a new task (optional but useful for completeness).
- `DELETE /tasks/{id}` — soft-delete is not needed; the existing schema already archives completed tasks after 30 days.

Validation rules:

- `status` must be one of `Todo`, `In Progress`, `Completed`, `Backlog` (or the exact set already used in the DB).
- `priority` must be `low`, `medium`, `high`.
- `due_date` must be `YYYY-MM-DD` or empty.
- `phase` must be an integer ≥ 0.
- `github_issue` should be stored as the issue number only (`42`) and rendered as a link to the configured repo.

Implementation notes:

- Reuse `db_query` / `db_execute` style helpers.
- Keep the existing `tasks_updated_at` trigger working by letting SQLite set `updated_at` automatically.
- Keep the existing FTS5 triggers intact by updating `name` and `notes` normally.
- Return the updated task in the JSON response so the dashboard can refresh the card without a full page reload.

### Phase 2 — Inline task editing UI

Add a lightweight edit experience to the dashboard.

Option A (recommended): **Modal editor**

- Add an “Edit” button on each task card.
- Clicking it opens a modal form pre-filled with the task’s current values.
- The form has fields for name, status, priority, category, phase, due date, GitHub issue, notes.
- Save calls `PATCH /tasks/{id}`; on success the dashboard re-fetches `/tasks/current` and `/tasks/summary`.

Option B: **Expand-in-place card editor**

- Same fields, but the card expands inline.
- Faster for bulk edits, more complex to implement cleanly.

Recommended starting with Option A because it is simple, keeps the layout stable and is easy to make accessible.

UI/UX details:

- Use the existing dark glass-morphism style.
- Show a loading state on the save button.
- Show validation errors next to the relevant field.
- Close the modal on successful save or Escape key.
- Add a floating “+ New task” button that opens the same modal in create mode.

### Phase 3 — Automated enrichment

Before asking the user to fill in 200+ tasks by hand, automatically populate fields where we can confidently infer the value.

#### 3.1 Detect GitHub issue references

Many task notes already mention issues like `#42`, `owner/repo#42` or full GitHub URLs. A background enrichment pass can extract the issue number and write it to `github_issue`.

Regex candidates:

- `#(\d+)` when it appears in notes.
- `(?:https?://github\.com/[^/]+/[^/]+/issues/(\d+))`
- `\b[\w-]+/[\w.-]+#(\d+)\b`

Rules to avoid false positives:

- Only update `github_issue` if it is currently empty.
- If multiple references exist, pick the first one or store the most specific one.
- Expose the enrichment as a one-time CLI command (`python -m personal_api_hub.enrich_tasks`) and as a button on the dashboard so the user can review before applying.

#### 3.2 Suggest due dates from priority

Because almost no tasks have due dates, we can add a bulk-suggestion tool:

- For each open task without a due date, suggest a date based on priority and creation date:
  - `high` → +3 days
  - `medium` → +7 days
  - `low` → +14 days
- Show the suggestions in the dashboard as a “Bulk schedule” preview, let the user approve or adjust.
- Store the chosen date in `due_date`.

This is intentionally heuristic; the user remains in control.

#### 3.3 Infer phase from status

If `phase` is 0 and status is `In Progress`, set `phase` to 1. If status is `Completed`, set `phase` to a configured final phase (e.g., 5). This gives the donut chart and task cards a more meaningful distribution immediately.

### Phase 4 — Richer dashboard rendering

Once the fields are populated, improve how they are shown:

- **Due dates**: render relative text (`Today`, `Tomorrow`, `3 days overdue`) with color-coded badges.
- **GitHub issues**: render as `Issue #42` link pointing to `https://github.com/{REPO}/issues/{number}`. Add a config option or env var for the default repo, e.g. `GITHUB_REPO=pixel-lab/vibe-coding`.
- **Project**: join `tasks.project_id` with `projects.name` and show the project on the card.
- **Tags**: read `task_tags` + `tags` and render colored tag pills.
- **Phase**: render as a small progress stepper or simply `Phase N` with a visual bar.
- **Empty state**: when a field is still empty, hide the label instead of showing “No due date” for every card. This reduces noise after enrichment has run.

### Phase 5 — Testing & validation

Add tests for every new backend route and UI behavior:

- `test_get_task_by_id`
- `test_patch_task_updates_field`
- `test_patch_task_validation_errors`
- `test_create_task`
- `test_enrich_github_issue_detection`
- `test_due_date_suggestion_preview`
- `test_dashboard_includes_edit_button_and_modal`
- `test_dashboard_renders_github_issue_link`

Run the full validation after each phase:

```bash
just ci
```

## Configuration

Introduce a small settings section (env vars or a local config file) for values that are not in the database:

- `GITHUB_REPO` — default repo used to turn `github_issue` numbers into links.
- `DEFAULT_PHASES` — mapping of status → default phase for the inference step.
- `DUE_DATE_OFFSETS` — mapping of priority → suggested day offset.

## Acceptance criteria

- [ ] `PATCH /tasks/{id}` exists and validates input.
- [ ] The dashboard can edit any open task without leaving the page.
- [ ] GitHub issue references are extracted from notes where possible.
- [ ] Due dates can be suggested and applied in bulk.
- [ ] Empty fields are hidden or rendered gracefully, not repeated on every card.
- [ ] `just ci` passes.
- [ ] The dashboard still reflects real `~/vibe_coding.db` data.

## Suggested first step

Start with Phase 1 (`PATCH /tasks/{id}`) and the modal editor (Phase 2). That immediately makes the empty fields editable. Then run the enrichment scripts (Phase 3) to back-fill as much as possible automatically.

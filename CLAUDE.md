# Open Timesheets

Timesheets for Odoo 19 Community. [docs/DESIGN.md](docs/DESIGN.md) is the goal
and the decisions; read it first. One of the open apps, next to Planning,
Approvals and others.

## Layout

| Path | What |
|---|---|
| `pan_timesheets/` | The app: week, timer, approval, reminders, contract |
| `pan_timesheets_sale/` | Invoice approved hours only; installs itself with `sale_timesheet` |
| `pan_timesheets_helpdesk/` | The timer on a ticket; installs itself with the OCA's `helpdesk_mgmt_timesheet` |
| `pan_timesheets_attendance/` | The timer from check in to check out; installs itself with `hr_attendance` |
| `pan_timesheets_time_control/` | One timer next to the OCA's `hr_timesheet_time_control`; installs itself with it |
| `docs/SCENARIOS.md` | One line per expectation, with how it was run |
| `docs/screens/` | Screenshots, made by the e2e script |
| `tools/` | The checks below |

In `pan_timesheets/models/`: `analytic_line.py` is the lock; `guard.py` how our
own methods write past it; `lock.py` makes two people at once wait for each
other; `approval.py` the closed periods; `week.py` and `week_approve.py` what
the screens call; `timer.py` the timer; `hr_employee.py` who approves whom;
`hr_employee_contract.py` the contract; `reminder.py` the mails.

## Checks

```bash
tools/ci_test.sh                  # Docker: official odoo:19.0 image with Chrome, tests and uninstall, twice
RUNS=alone tools/ci_test.sh       # only without Sales and Time Off
BASE_REF=origin/main tools/ci_version_bump.sh
ruff check . && ruff format --check .             # the version in .github/workflows/ci.yml
BASE=http://127.0.0.1:8069 DB=timesheets node tools/e2e/run.cjs   # a running Odoo, admin/admin
```

CI does not run the e2e script: run it by hand. `SHOTS=docs/screens` makes the
screenshots too.

## Rules

- Approved hours cannot be got around. Every public method and every write is
  open over the API: a new one checks for itself who calls it, and has a test
  in `tests/test_rpc.py`.
- What writes hours calls `pan.timesheet.lock._touch` first, for everybody
  whose hours it touches. A change there keeps `test_concurrent.py` green.
- The state of the approval is written through `guard.own()` only. Never look
  at a value in the context to decide that a caller is us.
- The screen sends what it saw. When that is no longer so, nothing is written.
- A timer goes only in the transaction that writes its hours.
- Days are those of the person, the database is UTC, the clock is the server's.
- Hours are in the unit of the company: convert with `_pan_unit`, never by 8.
- Sales is never a dependency of `pan_timesheets`.
- Fields we add to Odoo's models carry the `pan_` prefix.
- The OCA's modules are AGPL-3: read them, copy nothing.
- Bump `version` in a module's `__manifest__.py` on every change to it once
  there is a release.
- A scenario in docs/SCENARIOS.md stays `todo` until it ran. README.md
  promises nothing that is not proven there.
- A test proves behaviour: it fails without the change. Never weaken or skip
  one to get green. Nothing in a test or a lab sends real mail.
- Every text on the screen has a Dutch translation (`test_dutch.py`).
- A Python file stays under 500 lines.
- English for code, commits and docs. Short, standard Odoo words on the
  screen. No em-dashes in user-facing text. Public repository: no customer
  names, hosts, personal data or secrets.

## Odoo Enterprise's code

Odoo Enterprise's code is confidential: never open, search, copy, quote or
summarize it, even if you can reach it. That covers `odoo/enterprise`, `+e`
source archives, the files of an Enterprise database or container, and pieces
of it in a chat, issue or search result. The same goes for another vendor's
app for the same job.

Work from Odoo's public documentation (note the page and the date in
`docs/PARITY.md`), Community's code, OCA code within its licence and with
credit, and what users say they need. Names and types of fields in a database
that is migrated are for the migration only.

If you did see some of it: stop, change nothing in this repository, and report
what you saw. Never remove a `Claude-Session` line from a commit.

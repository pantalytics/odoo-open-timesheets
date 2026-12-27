# Open Timesheets for Odoo Community

People fill in their week or run a timer, and their approver approves it, on
Odoo 19 Community. It works on Odoo's own timesheets: tasks, reports and
invoices keep working.

**In development.** Nothing here is released yet. What the app has to do is in
[docs/DESIGN.md](docs/DESIGN.md). What was tried, and what came out, is in
[docs/SCENARIOS.md](docs/SCENARIOS.md): a line that says `todo` or `✗` there is
not proven, so do not count on it.

![A week with its totals and the contract](docs/screens/week.png)

## What it does

- **My Week**: hours per project and task, with the totals of the day and the
  week. Type, move with the arrows, add a line, copy last week and undo it. By
  day, week or month; on a phone one day at a time. It suggests your tasks with a
  deadline or planned work, and shows what is left of their allocated time.
- **Team**: the hours of everybody you approve in one grid, by employee or by
  project, for a week or a month.
- **Several at once**: choose days in the calendar and add hours to all of them,
  or merge entries in the list into one.
- **A timer** in the top bar, in the week and on a task. One per user, and it
  survives a reload. Rounding and a minimum per company. It opens on the project
  you use most, and Enter starts and stops it. In My Week every line has a
  letter: press it to start or stop, with Shift to add 15 minutes.
- The same timer on a **ticket** of the OCA helpdesk, and, when you turn it on,
  from **check in** to check out.
- **Approve**: everybody you approve, with their hours, contract and difference,
  and who is missing hours.
  Approved hours are locked: in the week, in lists, on a task, by import and
  over the API. Reopen undoes it.
- **Contract**: what the working hours ask, minus time off, next to what was
  written.
- **Reminders** by mail, each week or month, to who misses hours and to who has
  hours to approve. Off until you turn them on.
- With Sales: invoice approved hours only, per company.
- With Sales: billable hours of the month against a target per employee, in My
  Week. Off until you turn it on.
- A leaderboard next to it, also off. Ranking colleagues is sensitive in Europe:
  ask your works council or privacy officer first. It shows name, picture and
  hours; while it is off nothing about others leaves the server.
- In English and Dutch.

## Modules

| Module | What | Needs |
|---|---|---|
| `pan_timesheets` | The app | `hr_timesheet` |
| `pan_timesheets_sale` | Invoice approved hours only, billing rate and leaderboard; installs itself with `sale_timesheet` | `pan_timesheets`, `sale_timesheet` |
| `pan_timesheets_helpdesk` | The timer on a ticket; installs itself with `helpdesk_mgmt_timesheet` | `pan_timesheets`, `helpdesk_mgmt_timesheet` ([OCA/helpdesk](https://github.com/OCA/helpdesk)) |
| `pan_timesheets_attendance` | The timer starts at check in and stops at check out, off until you turn it on; installs itself with `hr_attendance` | `pan_timesheets`, `hr_attendance` |
| `pan_timesheets_time_control` | One timer where the OCA has one too; installs itself with `hr_timesheet_time_control` | `pan_timesheets`, `hr_timesheet_time_control` ([OCA/timesheet](https://github.com/OCA/timesheet)) |

## Installing

You need Odoo 19 Community, nothing from outside Odoo. For the timer on tickets
also OCA/helpdesk and OCA/timesheet.

1. Get this repository on the server, branch `19.0` once there is a release,
   `main` until then.
2. Put its folder on `addons_path`, next to Odoo's own:
   `addons_path = /path/to/odoo/addons,/path/to/odoo-open-timesheets`
3. Restart Odoo, choose Update Apps List, and install Open Timesheets.
4. Choose the Timesheet Approver on the Settings page of each employee. Without
   one, the manager approves. Whose hours nobody can approve are for the
   Timesheets Administrators.

A module that installs itself does so with the first of its neighbours that you
install after it is there. When both were installed before an update brought it,
install it yourself in Apps.

Uninstalling writes the hours of running timers first; a timer that ran for more
than 10 hours leaves an entry of 0 hours with its start, and one without a
project goes to the internal project of the company. All hours stay; who approved
them does not.

## Rights

Odoo's own rights of Timesheets, nothing new to give out.

| Who | Does |
|---|---|
| User: own timesheets only | Fills in their own week, runs a timer |
| User: all timesheets | The same, and approves the employees they are the approver or manager of |
| Administrator | Approves everybody in their companies |

## Layout

| Path | What it is |
|---|---|
| `pan_*/` | The Odoo modules |
| `tools/ci_test.sh` | Installs the modules in fresh databases, runs their tests and uninstalls them. Needs Docker |
| `tools/ci_version_bump.sh` | Fails when a module changed and its version did not go up |
| `tools/e2e/run.cjs` | Fills in and approves in a browser (Node, Playwright), also on a phone and with two tabs |
| `tools/e2e/timer.cjs` | The timer with keys, on a ticket and from check in to check out |
| `tools/e2e/billing.cjs` | The same for the billing rate and the leaderboard |
| `tools/e2e/grid.cjs` | The same for day and month, the team, merging and the calendar |
| `docs/DESIGN.md` | The goal, the decisions, and where the data of Enterprise goes |
| `docs/SCENARIOS.md` | What people do with it and what goes wrong, and how each was run |

## Branches

`main` is the source. `19.0` is the release branch for Odoo 19 and is what
servers install from. A release is a PR from `main` into `19.0`.

## Licence

LGPL-3.0 or later (`LICENSE`), by Pantalytics B.V. Not affiliated with Odoo
S.A. There is no code from Odoo Enterprise in this repository.

Written by Rutger's AI agent (Pantalytics), not reviewed by a human.

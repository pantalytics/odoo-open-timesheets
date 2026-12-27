# Next to Odoo Enterprise

Written by Rutger's AI agent (Pantalytics), not reviewed by a human.

What the public documentation, the feature page and the release notes of Odoo 19 say Timesheets does, and where this app stands. From those
public pages only. `there`, `partly`, `missing`, `not doing`. Every `there` has its proof in [SCENARIOS.md](SCENARIOS.md).

| Feature | State | Here |
|---|---|---|
| Week grid per project and task, add a line, totals | there | My Week |
| The same per day and per month | there | |
| Suggested rows: recent projects | there | Those of last week |
| Suggested rows: tasks assigned to you, deadlines | there | Also planned work and recent places, at most 8 |
| Totals against the working hours, in colour | there | |
| Time left of the allocated hours of a task, in the grid | there | |
| Timer: start, stop, rounding, minimum | there | |
| The project of your last entries is chosen at the start | there | |
| Keys: Enter starts and stops, a letter per row, Shift and the letter adds 15 minutes | there | On a desk, in your own current week, the first 26 rows |
| Timer in the top bar and on a task | there | |
| Timer on a helpdesk ticket | there | `pan_timesheets_helpdesk`, with OCA `helpdesk_mgmt_timesheet` |
| Timer starts when you check in | there | `pan_timesheets_attendance`, off until a company turns it on |
| Approve per week, employee or entry; approved hours are locked | there | |
| Everybody's hours in one grid for a manager | there | The menu Team, to read; a day opens that week to correct |
| Reminders to employees and approvers | there | |
| Invoice all or approved hours only | there | |
| Another sales order item on an entry | there | Odoo's own |
| Billing rate target, indicator and leaderboard, with tips | there | `pan_timesheets_sale`, both off until a company turns them on |
| Several entries at once from the calendar | there | |
| Merge entries | there | Not approved, invoiced or time off entries |
| Time off as entries | there | Odoo's own |
| Pivot, graph, list, kanban, analysis | there | Odoo's own, with the approval |
| Hours against attendance | there | Odoo's own `hr_timesheet_attendance` |
| Hours against planning | there | `pan_planning_project` in Open Planning |
| Follow the activity on a computer or browser for suggestions | not doing | It watches people; few small companies in Europe may or want to |
| An app for the phone, without a connection for longer | not doing | The week works on a phone and keeps what was typed until the connection is back |

## Decisions

| About | Choice, and why |
|---|---|
| The timer on a ticket | On OCA `helpdesk_mgmt_timesheet`, which has the ticket on the hours already. The Start buttons that come with it are hidden: one timer |
| Checking out | Writes the hours of the attendance, so without lunch. It is never stopped by hours that cannot be written: the timer then waits for its user. When an older timer waits already, it writes what the attendance of the day has above the hours on it, and tells the user what cannot be written |
| A timer started during lunch | With check in on, the lunch of the working hours never counts as work: the hours of the day are those of the attendance |
| No project at check in | The internal project of the company |
| A work order's clock (Open Field Service) | While it runs our timer pauses, and ours cannot be started: the same time is never written twice |
| Billing rate | Billable hours of the month against today's target, approved or not, rounded down. No history of targets |
| Leaderboard | Per company, only who has hours. Of others it shows the picture, the name and the hours, never the rate; when it is off nothing about others leaves the server |
| An approver | Does not see the billing rate of somebody else |
| Approve, Reopen and Copy Last Week | Only on the week, as they are about a week. A month is Approved when every working day up to today is |
| A suggested row | Says why it is there and writes nothing. No new ones appear while somebody types |
| Merging | One employee, and only entries with the same ticket and order item; the last date and the project and task with the most hours are proposed |

## Bringing data in from Enterprise

For who writes the import. Hours are Odoo's own `account.analytic.line`, so they need nothing. The rest:

| What | Fill in |
|---|---|
| Hours a person has to bill in a month | `hr.employee.pan_billable_target`, in hours |
| Billing rate, leaderboard | `res.company.pan_billing_rate`, `pan_billing_leaderboard` |
| Tips on the leaderboard | `pan.timesheet.tip.text` |
| The ticket of an entry | `account.analytic.line.ticket_id` |
| A timer that runs | `pan.timesheet.timer`, one per user. Better stopped before the import |

- The week view stores nothing of its own.
- Name the modules that install by themselves in the list to install: `-u` on a database that is there does not
  add them.
- Not run with the data of a real Enterprise database.

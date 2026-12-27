# Open Timesheets: design

Written by Rutger's AI agent (Pantalytics), not reviewed by a human.

## Goal

People fill in their week and managers approve it on Odoo 19 Community without missing Enterprise's Timesheets, and a
company can bring its Enterprise data along.

**Done:**
1. A week grid per project and task: type hours, add a line, copy last week, totals, keyboard, and a phone layout of its own.
2. A timer: one per user, survives a reload, two tabs are safe, hours are never lost. Rounding and a minimum.
3. The employee's approver approves; approved hours are locked on every way in. Who may approve can undo it.
4. Reminders to employees and approvers by mail: per company, off by default, once, in the reader's language.
5. Hours next to the contract: working hours, part-time, time off, time zones.
6. Invoicing only approved hours, as an option.
7. Every column of the Enterprise app has a place or a written reason: [the table](#where-the-columns-of-an-enterprise-database-go).

## Use, extend or write our own

Weighed: the 19.0 branch of OCA `timesheet`, read on 26 December 2026. Both modules are AGPL-3; ours is LGPL-3, so nothing was copied.

| Need | `hr_timesheet_sheet` | `hr_timesheet_time_control` |
|---|---|---|
| Week grid | A matrix inside a sheet record that is first made and saved; needs `web_widget_x2many_2d_matrix`. No layout for a phone | No |
| Timer | No | A timesheet line with a start time and 0 hours. Nothing in the database stops a second one: with two running it asks the user to stop them by hand |
| Approval | A sheet per period, submitted and reviewed. Reviewers are a whole group (HR or all timesheet approvers), not the approver of this employee | No |
| Lock | Checks the sheet of a line, and a key in the context (`skip_check_state`), which anybody can send over RPC, turns it off. A new line in an approved period makes no error: it is left without a sheet | No |
| Hours against the contract, rounding, reminders | No | No |
| Depends on | `sale_timesheet`, so Sales and Accounting come with it | `hr_timesheet` |

**Our own.** The lock and the one timer are the heart of this app and are what these two leave open; extending them would
mean replacing those parts, under AGPL-3, with Sales as a dependency. What both do well was taken as an idea, not as code:
hours stay ordinary `account.analytic.line` records, so every report, task and invoice of Community keeps working.
Somebody who wants a sheet that is submitted as a document is better off with `hr_timesheet_sheet`.

## Parts

| Module | What | Licence |
|---|---|---|
| `pan_timesheets` | The app: week, timer, approval, reminders, contract, analysis. Depends on `hr_timesheet` | LGPL-3 |
| `pan_timesheets_sale` | Installs itself with `sale_timesheet`: invoice only approved hours, per company | LGPL-3 |

## Decisions

1. **Hours stay Odoo's.** No copy of a timesheet anywhere: the week, the timer and the approval read and write
   `account.analytic.line`, in the unit the company chose (hours or days).
2. **One way in for a cell.** The screen sends what it showed (`seen`) and what it wants. When somebody changed the cell
   meanwhile, nothing is written and the screen shows what is there now.
3. **Approval is a state on the line** (`pan_approval_state`) **and a closed period per employee** (`pan.timesheet.approval`).
   The state locks what is there; the period stops new hours from being added next to it.
4. **The lock is on the model**, so it holds for the screen, a task form, an import, RPC and superuser rights alike. Our own
   methods write with an object that exists only inside the server, so no key in a context can stand in for it.
5. **Who approves:** the employee's Timesheet Approver; without one, the employee's manager; and a Timesheets Administrator
   for everybody in their companies. The first two also need the right User: all timesheets. Nobody approves their
   own hours except an Administrator.
6. **What was seen is what is approved.** When hours changed after the approver opened the screen, that person is not
   approved and is named; the others are.
7. **Two at the same moment.** Every change of somebody's hours, approving included, writes one row per employee
   (`pan.timesheet.lock`), so the second of two starts again with what the first left.
8. **The timer is a record of its own** (`pan.timesheet.timer`), unique per user in the database, with the start time of the server.
   It is removed in the same transaction that writes its hours. When the hours cannot be written, the timer keeps running.
9. **Reminders** are remembered per person and period with a unique key, so a second run or a second server cannot mail twice.
10. **Uninstalling** writes the hours of running timers first. Hours themselves are Odoo's and stay.

## Choices the decisions left open

The simplest that a small company expects. Changing one is a change to this list.

| About | Choice |
|---|---|
| A week on the screen | Starts on the first day of the week of the company: a setting, at first the day of the language of the company, or Monday. The week, approvals and reminders all use it. Periods that were approved before a change stay approved |
| Rows | Projects and tasks with hours this week, and in your own week also those of last week, empty, ready to type in. They keep their place on the screen until another week is opened, also when emptied |
| A cell with more than one entry | Opens a list of them instead of guessing which one to change. So does the button beside the hours, for a description |
| Emptying a cell | Deletes its entry, description included. Not when the project or task is out of reach of the user: those hours are shown, locked |
| Hours on one day | 0 to 24 in one cell from the week. Lists and imports keep Odoo's freedom |
| Copy last week | Hours and descriptions, only into days without any hours and only on days the person works. Says how many entries, and how many not and why; when more than one reason holds, the first of: approved, no working day, the day has hours, project or task not in use. With Undo: that leaves alone what was changed since, and says how many. With flexible hours every day counts as a working day, except a full day off. Time off, corrections below zero, closed tasks and archived projects are left out |
| A period that is not over | Closed up to today. Hours planned after today are not approved yet |
| Nothing filled in | Nothing to approve: the week stays open |
| Entries of 0 hours | Wait for nobody and close no week. They are approved along with real hours |
| Missing | Less than the contract up to and including today. An approved week is not missing: somebody said it is good |
| Choosing an approver | Every internal user of the company can be found; saving names the right that is missing, or that they do not work in the company of the employee. That says more than an empty list |
| Back in the browser | Asks before what was typed in the week or in a list of entries is lost. The X and Escape of the list close it as every dialog in Odoo. Approve keeps its week, filter and search in the address |
| Changing approved hours | Only after Reopen, also for the approver. Opening one entry opens its day. A partly approved week can be approved again |
| Submit | There is none: the reminder and the approver's screen show who is not done |
| Refuse | There is none: the approver leaves it open or corrects it |
| What an approver sees | All hours of who they approve, in the week screen also those on private projects and in another company, as they answer for the total |
| Time off | Entries that Odoo makes of leave need no approval and are not locked: they follow the leave |
| Timer rounding | Up to the next step, at least the minimum, whole minutes. Per company, off by default. Typed hours are never rounded |
| A timer on an approved day | Not started there. One that ran when its day was approved asks for another day and proposes the nearest open one up to today, never a day still to come; the time is never lost |
| A timer at the uninstallation | Nobody can be asked any more: its hours are written on the day itself, also when that is approved. Without a project they go to the internal project of the company, as Timer without a project. After more than 10 hours nobody knows what was worked: 0 hours, a description with the start, and a line in the log |
| Timer over midnight | Counts for the day it was started, on the clock of the user. The question after a long time names that day |
| A timer longer than 10 hours | Asks how long it was before it saves |
| The same work twice a day | A timer without a description adds to the entry without one, so a day does not fill up with pieces |
| Contract hours | By the working hours valid that day (the versions of the employee) in the employee's time zone, minus time off. Nothing before the first version or outside the contract. Who has no working hours set has nothing to compare |
| Reminder to an employee | When a week or month ended with less than the contract. The first one is for the period in which it was turned on |
| Reminder to an approver | One mail with everybody who has hours waiting. Whose hours nobody can approve, because there is no approver or manager with the right, or that user is archived, go to the Timesheets Administrators of the company |
| Reminder at | 8:00 on the clock of the company, some days after the end. A mail starts on the day after the last one that was mailed about, also after another setting or a run that was missed: one mail, and never more than 31 days back. Turning it off keeps that day. Turning it on starts with the period that is running, or later when those days were mailed about already |
| Invoicing | Only for services invoiced on delivered timesheets, by [one rule](#what-an-order-delivers-and-invoices). The order says how many hours wait for approval, to every salesperson who may read it; a link only for who may read all those hours |
| The link from hours to an invoice | Only made by invoicing, never by hand. Opening or changing hours, or another order item, lets go of an invoice that was cancelled; that it was there is kept in Earlier Invoices, so posting it again counts them once. Only an invoice of the same order item counts |
| Sales order item of open hours | An employee may choose it for their own hours, as in Odoo |
| Reopen after invoicing | Reopening a week leaves invoiced hours approved, says how many, and opens the rest, so what was forgotten can be added. With nothing to open nothing changes: forgotten hours go on another day. Hours stay approved only for an invoice they are on themselves, until it is cancelled or credited in full |
| Sales order item of approved hours | A salesperson may still change it: it says who pays, not how long it took |
| Deleting an employee with approved hours | Refused; archive instead |
| Not there | Submitting, a merge wizard, planned hours in the grid, working without a connection for longer: what was typed stays in its cell and is sent when the connection is back, but not after the page is closed, and it asks before that |

## What an order delivers and invoices

With the option on, an order item behaves as in Odoo if the open hours did not exist. Hours that were invoiced already
are the exception: open or not, they count up to what they were invoiced for, so the order never asks for that money
back. Where the two cannot both be: open hours are never put on an invoice, then approved hours can always be invoiced,
then the number is exact.

The numbers are delivered, invoiced and to invoice. Every line is a case of `pan_timesheets_sale/tests/test_rule.py`,
that also runs it in plain Odoo; it has more of them. The first table is the same as in Odoo, with open hours around that
change nothing.

| Approved hours | Then | As in Odoo |
|---|---|---|
| 8 | Invoice | 8, 8, 0 |
| 8, later 4 | Invoice the 8 | 12, 8, 4 |
| 8 | Quantity on the invoice raised to 10 | 8, 10, -2 |
| 8, later 1 | The same, then the wizard: it invoices the 1 | 9, 11, -2 |
| 8 | The same, then the wizard without new hours: a credit note | 8, 8, 0 |
| 8 | Quantity lowered to 5 | 8, 5, 3 |
| 8, later 4 | Credit 2 | 12, 6, 6 |
| 8, later 4 | Credit 2, then invoice the period of the 4 | 12, 10, 2 |
| 8 | Credit all | 8, 0, 8 |
| 8 | Cancel; post it again | 8, 0, 8; 8, 8, 0 |
| 8 | Cancel, invoice again, post the first again | 8, 16, -8 |
| 8 and 4 | Invoice the period of the 4 | 12, 4, 8 |
| 8, later 4 | Cancel, open, approve, post again; invoice the period of the 8: nothing | 12, 8, 4 |
| 8, later 4 | Reverse and Create Invoice, post the new one, invoice the 4 | 12, 12, 0 |
| 8, later 4 | Cancel, open, approve, post again, Reverse and Create Invoice; invoice the period of the 8: nothing | 12, 8, 4 |
| 8, later -3 | Invoice before the correction | 5, 8, -3 |

| Open hours that were invoiced | Ours | Odoo, that counts all hours |
|---|---|---|
| 8 invoiced, option turned on | 8, 8, 0 | 8, 8, 0 |
| The same, 4 new ones approved | 12, 8, 4 | 12, 8, 4 |
| The same, 4 new ones open | 8, 8, 0 | 12, 8, 4 |
| 8 invoiced as 5, option turned on | 5, 5, 0 | 8, 5, 3 |
| 8 invoiced, 2 credited, option turned on | 6, 6, 0 | 8, 6, 2 |
| The same, 4 new ones approved | 10, 6, 4 | 12, 6, 6 |
| The same, those 4 invoiced, by period or not | 10, 10, 0 | 12, 10, 2 or 12, 12, 0 |
| 8 invoiced, all credited, option turned on | 0, 0, 0 | 8, 0, 8 |
| 10 invoiced, option turned on, then off, 4 new ones open | 14, 10, 4 | 14, 10, 4 |
| Option on, 8 invoiced, cancelled, opened again | 0, 0, 0 | 8, 0, 8 |
| The same, posted again | 8, 8, 0 | 8, 8, 0 |
| The same, changed to 12 before that | 8, 8, 0; approved 12, 8, 4 | 12, 8, 4 |

Which hours were on which invoice is written down when a link goes (`pan_earlier_invoice_ids`) and not worked out from the
quantities afterwards. At the installation of `pan_timesheets_sale` it is worked out once for invoices with a credit
note, where Odoo took the link away: the hours without a link that were there, never more than the invoice was for. When
those do not add up to it exactly, the first ones that fit are taken and the log names the order, to check by hand.

An invoice for a period is for the new hours in it, and not for new hours of other days. After a credit note Odoo looks at
the total that is left instead, and so do we. Next to the tables, `test_random.py` compares random series with Odoo.

## For the modules that connect

| Hook | For |
|---|---|
| `account.analytic.line._pan_unlocked_fields()` | Fields that may change on approved hours, such as an invoice |
| `account.analytic.line._pan_get_used()` | Which hours were used, such as on an invoice, and stay approved when their week is opened again |
| `account.analytic.line._pan_check_reopen()` | Refusing to reopen these hours |
| `account.analytic.line._pan_get_lock_reasons()` | The word at the lock: Approved, Invoiced |
| `hr.employee._pan_expected_hours(first, last)` | Contract hours per day |
| `hr.employee._pan_approvable_domain()` | Whose hours this user approves |

## Where the columns of an Enterprise database go

For Migrate. The columns are those of Odoo 19.0. Not built or tried yet: these are the places.

| Model | Column | Place, or why not |
|---|---|---|
| `account.analytic.line` | `validated` | `pan_approval_state`: true is `approved`, false is `open`; `time_off` when the line has `holiday_id` or `global_leave_id`. Who approved and when is not in Enterprise's table: `pan_approved_by_id` and `pan_approved_on` stay empty |
| | `amount` | The same column: it is Community's |
| `hr.employee` | `last_validated_timesheet_date` | One `pan.timesheet.approval` for the employee, up to that date. A list of periods and not one date, so that approving March does not close February |
| | `timesheet_manager_id` | `pan_timesheet_approver_id` |
| `hr.employee.public` | `timesheet_manager_id` | `pan_timesheet_approver_id`, read from the employee |
| `res.company` | `timesheet_mail_employee_allow`, `timesheet_mail_employee_interval`, `timesheet_mail_employee_delay` | `pan_remind_employee`, `pan_remind_employee_interval`, `pan_remind_employee_delay` (1 to 28 days: anything outside becomes the nearest) |
| | `timesheet_mail_allow`, `timesheet_mail_interval`, `timesheet_mail_delay` | `pan_remind_approver`, `pan_remind_approver_interval`, `pan_remind_approver_delay` |
| | `timesheet_mail_employee_nextdate`, `timesheet_mail_nextdate` | None: `pan_remind_employee_next` and `pan_remind_approver_next` follow from the three above |
| `hr.employee` | The monthly billing time target | `pan_billable_target`, in hours, also when the company writes days. The public documentation gives no column name and our list of columns does not have it: Migrate must look up the name and the unit |
| `res.company` | The switches for the billing rate indicators and leaderboard | `pan_billing_rate`, `pan_billing_leaderboard`. Migrate must look up the names, and whether they are per company or for all |
| Leaderboard tips | | `pan.timesheet.tip`, `text`: only tips the company wrote itself. Those of Odoo are its text and are not copied |
| `res.config.settings` | `timesheet_min_duration`, `timesheet_rounding` | `pan_timer_minimum` and `pan_timer_rounding` on every `res.company`. The settings table is temporary: Migrate reads the values where that database keeps them |
| `hr.timesheet.stop.timer.confirmation.wizard` | `time_spent`, `timesheet_id`, `timesheet_name` | None: a wizard, nothing to keep. Its job is the question when a timer ran for more than 10 hours |
| `hr_timesheet.merge.wizard` | `date`, `employee_id`, `encoding_uom_id`, `name`, `project_id`, `task_id`, `timesheet_ids`, `unit_amount` | None: a wizard, nothing to keep. Merging is not here: a timer adds to the entry of that day by itself, and the list behind a cell changes and deletes the rest |
| `timesheets.analysis.report` | `validated`, `validated_status` | `pan_approval_state` on the same report. A report, nothing to keep |
| `timesheet.grid.mixin`, `project.project`, `project.task`, `res.users`, `ir.module.module` | no stored columns | Nothing to move |

A running timer in an Enterprise database is not in this list of columns: stop timers before the move.

## Rules

Our fields on others' models carry `pan_`. Odoo Enterprise's code is never opened, copied or quoted, and neither is
the code of other vendors' apps for the same job: work from this page, the public user documentation, Community's code and
the OCA's (with its licence and credit). Public repository: no customer names. English, no em-dashes. A Python file stays under
500 lines. Standard Odoo words and widgets, no explaining sentences on the screen.

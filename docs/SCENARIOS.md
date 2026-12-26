# Scenarios

What somebody who fills in hours does with this app, what the approver sees of it, and what goes wrong. One line is
one expectation somebody can check. `must`: a user leaves over it. The last column says how each was run:

- `todo`: not run yet
- `unit`: an Odoo test; `js`: a JavaScript unit test; `http`: an Odoo test over HTTP or RPC
- `both`: an Odoo test with two transactions at the same moment
- `E01`: the check with that number in tools/e2e/run.cjs, in a browser
- `ci`: tools/ci_test.sh does it on every run
- `✗`: does not do what is expected, with the reason

Lines marked `*` are a choice that is in the list of choices in docs/DESIGN.md.

## Filling in the week

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| W01 | Employee | Opens the app | Their own week, with last week's projects ready to type in * | must | todo |
| W02 | Employee | Types 7:30, 7.5 or 7,5 in a cell | Seven and a half hours, saved; day and week totals follow | must | todo |
| W03 | Employee | Moves with Enter, Tab and the arrows | Next cell, nothing lost; Escape puts the old value back | must | todo |
| W04 | Employee | Adds a line: project, task | A row to type in; a task of another project is refused | must | todo |
| W05 | Employee | Empties a cell | The entry is gone * | must | todo |
| W06 | Employee | Types abc, -2 or 25 | Not saved, says why | must | todo |
| W07 | Employee | Copies last week | Hours in empty cells only, not on days off * | must | todo |
| W08 | Employee | Copies twice, or from two tabs | No doubles | must | todo |
| W09 | Employee | Opens a cell with two entries | A list of both with descriptions; the total is their sum | must | todo |
| W10 | Employee | Types in a tab that is old | Nothing is overwritten, the screen shows what is there | must | todo |
| W11 | Employee | Types in the same cell in two tabs at once | One wins, the other hears it | must | todo |
| W12 | Employee | Works on a phone | One day at a time, big fields, nothing to scroll sideways | must | todo |
| W13 | Employee | Works in a company that writes days | Types 0.5, eight-hour days make 4 hours | must | todo |
| W14 | Employee | Has a language where the week starts on Sunday | The week starts on Sunday * | | todo |
| W15 | Employee | Opens somebody else's week | Refused | must | todo |
| W16 | Approver | Opens an employee's week | Sees it and can correct it | must | todo |
| W17 | Employee | Has no employee record | Told so, no error | | todo |

## Timer

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| T01 | Employee | Starts, reloads, stops | Runs on; the hours are in the week | must | todo |
| T02 | Employee | Starts a second one | The first is stopped and its hours saved | must | todo |
| T03 | Employee | Starts in two tabs at once | One timer | must | todo |
| T04 | Employee | Stops in two tabs at once | The hours once | must | todo |
| T05 | Employee | Stops where hours cannot be written (approved, project closed) | Says why, the timer runs on | must | todo |
| T06 | Employee | Discards | No hours; asks first | must | todo |
| T07 | Employee | Forgets it overnight | Asks how long it was * | must | todo |
| T08 | Employee | Has the clock of the computer wrong | The time of the server counts | must | todo |
| T09 | Company | Minimum 15, steps of 15 | 3 minutes is 0:15, 16 minutes is 0:30 | must | todo |
| T10 | Employee | Starts just before midnight | The day of the start, on their own clock * | | todo |
| T11 | Employee | Starts and stops from a task | The same timer, on that task | | todo |
| T12 | Employee | Works elsewhere in Odoo | Sees the timer in the top bar and can stop it there | | todo |
| T13 | Employee | Stops a colleague's timer over RPC | Refused | must | todo |

## Approving

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| A01 | Approver | Opens Approve | Everybody they approve, with hours, contract, difference and what waits | must | todo |
| A02 | Approver | Approves a week | Locked, with who and when; the employee sees it | must | todo |
| A03 | Approver | Approves for somebody who is not theirs | Refused | must | todo |
| A04 | Approver | Approves their own hours | Refused, except an Administrator * | must | todo |
| A05 | Manager | Is the manager of somebody without an approver | Can approve; not when another approver is set | must | todo |
| A06 | Approver | Approves on a screen that is old | Not approved, named; the others are | must | todo |
| A07 | Approver and employee | Approve and type at the same moment | Never approved hours the approver did not see, never open hours in a closed week | must | todo |
| A08 | Approver | Selects entries in the list and approves | Those are locked, the week stays open | | todo |
| A09 | Approver | Reopens | Open again; stays in the history | must | todo |
| A10 | Employee, or approver of somebody else | Reopens | Refused | must | todo |
| A11 | Approver | Approves on Friday | Closed up to today, the weekend stays open * | | todo |
| A12 | Approver | Approves somebody with nothing filled in | Nothing happens * | | todo |
| A13 | Approver | Works in another company | Sees nobody there, approves nobody there | must | todo |

## The lock

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| L01 | Anybody | Changes, moves or deletes approved hours, in a list or over RPC | Refused | must | todo |
| L02 | Anybody | Adds or moves hours into an approved period | Refused | must | todo |
| L03 | Employee | Does so through a task | Refused, the task is not changed | must | todo |
| L04 | Employee | Does so by importing a file | Refused, with the line | must | todo |
| L05 | Anybody | Writes the state, who or when by hand, at create or with a key in the context | Refused | must | todo |
| L06 | Our own code | Writes approved hours with superuser rights | Refused | must | todo |
| L07 | Project manager | Moves a task to another project | Approved hours stay on the project they were made for | must | todo |
| L08 | Employee | Copies approved hours to an open day | An open entry | | todo |
| L09 | HR | Deletes an employee with approved hours | Refused | must | todo |
| L10 | HR | Approves or cancels leave in an approved week | Works, with the entries Odoo makes of leave | must | todo |

## Hours against the contract

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| C01 | Employee | Looks at the week | Contract hours per day and week, and the difference | must | todo |
| C02 | Part-timer | The same | Their own days | must | todo |
| C03 | Employee | Had a day off or a closing day | That day asks nothing | must | todo |
| C04 | Employee | Time off makes timesheet entries | Not counted twice | must | todo |
| C05 | Employee | Lives in another time zone | Their own days | must | todo |
| C06 | Employee | Started or left in the middle of the week | Only the days of the contract | must | todo |
| C07 | Employee | Has flexible hours, or none set | Hours per day of the calendar; nothing to compare | | todo |

## Reminders

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| R01 | Company | Installs the app | No mail | must | todo |
| R02 | Employee | Missed hours last week | One mail, their language, with the hours and a link | must | todo |
| R03 | Employee | Filled in everything, was off, or is approved | No mail | must | todo |
| R04 | Approver | Has people waiting | One mail with everybody | must | todo |
| R05 | Job | Runs twice, or two at once | One mail | must | todo |
| R06 | Company | Every month, 3 days after the end | On the 3rd, at 8:00 of the company | must | todo |
| R07 | Company | Turns it on today | No mail about last week * | must | todo |
| R08 | Company | Has another company with it off | Nothing there | must | todo |
| R09 | Job | Was down for a month | Only the last period * | | todo |
| R10 | Job | One company fails | The others get theirs | must | todo |

## Invoicing (pan_timesheets_sale)

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| I01 | Company | Leaves the option off | As Odoo does | must | todo |
| I02 | Salesperson | Invoices with the option on | Only approved hours, and only those are on the invoice | must | todo |
| I03 | Approver | Approves the rest later | The next invoice has the rest, nothing twice | must | todo |
| I04 | Company | Turns it on with old invoices | No credit for hours invoiced before | must | todo |
| I05 | Approver | Reopens invoiced hours | Refused; after cancelling the invoice it works | must | todo |
| I06 | Salesperson | Moves approved hours to another order item | Works; an employee cannot | | todo |
| I07 | Company | Has another company with it off | That one invoices everything | must | todo |

## Around it

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| X01 | Manager | Reports by employee, project or task | Approved and open apart | must | todo |
| X02 | Portal user | Calls our methods | Refused | must | todo |
| X03 | Admin | Uninstalls with a timer running and approved weeks | Clean; the hours of the timer are written, all hours stay | must | todo |
| X04 | Anybody | Opens every screen | No error in the browser | must | todo |
| X05 | Dutch user | Uses it | Everything in Dutch | | todo |
| X06 | Approver | Opens a week with 100 employees | Within two seconds | must | todo |
| X07 | Blind user | Uses the week with a screen reader | Can read and fill in | | todo; names and roles are there |
| X08 | Admin | Moves an Enterprise database here | Nothing lost | must | todo: Migrate's part |
| X09 | Employee | Reads the mail in Outlook, Gmail, a phone | Looks right | | todo |

# Scenarios

What somebody who fills in hours does with this app, what the approver sees of it, and what goes wrong. One line is
one expectation somebody can check. `must`: a user leaves over it. The last column says how each was run:

- `todo`: not run yet
- `unit`: an Odoo test; `js`: a JavaScript unit test; `http`: an Odoo test over HTTP or RPC
- `both`: an Odoo test with two transactions at the same moment
- `E01`: the check with that number in tools/e2e/run.cjs, in a browser
- `G01`: the check with that number in tools/e2e/grid.cjs, in a browser
- `ci`: tools/ci_test.sh does it on every run
- `✗`: does not do what is expected, with the reason

Lines marked `*` are a choice that is in the list of choices in docs/DESIGN.md.

## Filling in the week

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| W01 | Employee | Opens the app | Their own week, with last week's projects ready to type in * | must | unit, E01 |
| W02 | Employee | Types 7:30, 7.5, 7,5, 8u or 7h30 in a cell | Seven and a half hours, saved; day and week totals follow | must | unit, js, E02, E26 |
| W03 | Employee | Moves with Enter, Tab and the arrows | Next cell, nothing lost; Escape puts the old value back | must | js, E03 |
| W04 | Employee | Adds a line: project, task | A row to type in; a task of another project is refused | must | unit, E08 |
| W05 | Employee | Empties a cell | The entry is gone * | must | unit |
| W06 | Employee | Types abc, -2 or 25 | Not saved, stays in the cell and says why; asks before the week goes | must | unit, js, E04 |
| W07 | Employee | Copies last week | Only on days without hours, not on days off *; says how many | must | unit, js, E07 |
| W08 | Employee | Copies twice, or from two tabs | No doubles | must | both, E07 |
| W09 | Employee | Opens a cell with two entries | A list of both with descriptions; the total is their sum | must | unit, js, E05 |
| W10 | Employee | Types in a tab that is old | Nothing is overwritten, the screen shows what is there | must | unit, js, E06 |
| W11 | Employee | Types in the same cell in two tabs at once | One wins, the other hears it | must | both |
| W12 | Employee | Works on a phone | One day at a time, big fields, nothing to scroll sideways | must | js, E21 |
| W13 | Employee | Works in a company that writes days | Types 0.5, eight-hour days make 4 hours | must | unit |
| W14 | Company | Starts the week on Sunday | The week, approvals and reminders of everybody there do, in any language * | must | unit |
| W15 | Employee | Opens somebody else's week | Refused | must | http |
| W16 | Approver | Opens an employee's week | Sees it and can correct it | must | unit |
| W17 | Employee | Has no employee record | Told so, no error | | unit |
| W18 | Employee | Undoes the copy | The copied entries are gone, except those changed since | must | unit, js, E07 |
| W19 | Employee | Has a correction below zero in a cell | Can still save that cell; it is not copied | must | unit, js |
| W20 | Employee | Types a description without hours | Not saved, the hours are marked | must | unit, js |
| W21 | Employee | Has hours on a task they may no longer read | Seen, locked, and not deleted | must | unit, js |
| W22 | Employee | Has a line of time off | Seen, not to type in | | unit |
| W23 | Employee | Types a whole week in a new line | The line keeps its place and the field its focus | must | js, E08 |
| W24 | Employee | Loses the connection | What was typed stays, is sent when it is back or with Enter; asks before the week or page goes | must | js, E26 |
| W25 | Employee | Has a slow connection | What was typed stays in the cell, grey, until it is saved | | js |
| W26 | Employee | Has flexible hours and copies last week | Every day is copied, except full days off | must | unit |
| W27 | Employee | Undoes the copy after changing one copied cell, or after a second copy that found nothing | The unchanged ones go, and it says how many stayed | must | unit, js, E07 |
| W28 | Employee | Sees a lock | Approved or Invoiced: on hover, and in the list that a tap opens | | unit, js |
| W29 | Employee, approver | Leaves an earlier week and comes back with Back | The week that was left; from the menu it is this week | must | E30 |
| W30 | Employee | Types something wrong on a phone | Says why below the task, and marks the tab of that day | must | js, E34 |
| W31 | Employee | Copies a week with weekend, approved or closed work in it | Says how many were not copied and why; nothing to copy only after an empty week * | must | unit, js, E07 |
| W32 | Employee | Goes back in the browser with a changed list of entries open, the way to close it on a phone | Asks, and names what is not saved; Stay keeps it | must | js, E37 |
| W33 | Employee | Types something wrong on a wide screen or in a list of entries | The reason as text; the icon goes to that field | must | js, E34 |
| W34 | Employee | Types while the approver approves | Said once: approved now, and not changed | | js |

## Around the week

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| G01 | Employee | Chooses Day, Week or Month | The same lines and totals of that period, remembered in this browser | must | unit, js, G01 |
| G02 | Employee | Types in a day or a month | As in the week: an old screen writes nothing, and the answer is the same period | must | unit, js, G01, G02 |
| G03 | Employee | Looks at a month with an approved week | Those days are locked, the others open; the contract of a day is the one its week gives it | must | unit |
| G04 | Employee | Opens a period with an own open task that has its deadline or its planned work in it | It is there as a suggestion, with the reason; five at most, none they may not read, nothing written | must | unit, js, G04 |
| G05 | Employee | Worked somewhere in the four weeks before last week | Suggested, the latest first, three at most | | unit |
| G06 | Employee | Types in a suggestion | It is a line as any other, in its place; while they type nothing more is suggested | must | unit, js, G06 |
| G07 | Employee | Has hours on a task with allocated time | What is left of it, over it in red, by everybody together; nothing for a task they may not read | must | unit, js, G07 |
| G08 | Employee | Opens a mail about a week while they look at months | The week | must | js, G08 |
| G09 | Employee | Chooses Month on a phone | The month as a calendar with the total of each day, below it the lines of the chosen day | must | js, G09 |
| G10 | Approver | Opens Team | Everybody they approve, by day, against the contract, to unfold to projects and tasks | must | unit, js, G10 |
| G11 | Approver | Opens Team | Nobody else; who left is there in the periods with hours; an employee who approves nobody is refused | must | unit |
| G12 | Approver | Opens a month of 30 people and 3000 entries | Within 2 seconds | must | unit |
| G13 | Approver | Groups Team by project | The projects, with the people below them | | js, G13 |
| G14 | Approver | Clicks a name in Team | The same period of that person; Back returns to where they were | must | js, G14 |
| G15 | Approver | Clicks a day in Team | The week of that person, to correct and approve | must | js, G15 |
| G16 | Approver | Opens Team on a phone | A card per person, nothing to scroll sideways | must | G16 |
| G20 | Employee | Merges entries in the list | One with the sum; day, project, task and description to choose | must | unit, G20 |
| G21 | Employee | Merges approved entries, time off, of two employees, of two tickets, or into an approved day | Refused, and why | must | unit |
| G22 | Employee | Merges twice, at once, or while it is approved | The hours are there once, and nothing is approved unseen | must | unit, both |
| G24 | Employee | Merges a week of entries onto one day | Refused above 24 hours a day | must | unit |
| G25 | Employee | Types 8, clears it, types 7 | Saved; it once froze the browser | must | js |
| G23 | Employee | Merges invoiced entries, or with order items chosen by hand | Refused | must | unit |
| G30 | Employee | Chooses several days in the calendar and adds hours | An entry on each working day | | unit |
| G31 | Employee | Chooses approved days too | The others are written, the approved ones named; nothing about somebody else's | must | unit, G31 |

## Timer

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| T01 | Employee | Starts, reloads, stops | Runs on; the hours are in the week | must | http, js, E10 |
| T02 | Employee | Starts a second one | The first is stopped and its hours saved | must | unit |
| T03 | Employee | Starts in two tabs at once | One timer | must | both |
| T04 | Employee | Stops in two tabs at once | The hours once | must | both |
| T05 | Employee | Stops where hours cannot be written (project closed) | Says why, the timer runs on | must | unit |
| T06 | Employee | Discards | No hours; asks first | must | unit, E11 |
| T07 | Employee | Forgets it overnight | Asks how long it was, and names the day * | must | unit, js |
| T08 | Employee | Has the clock of the computer wrong | The time of the server counts | must | unit, E12 |
| T09 | Company | Minimum 15, steps of 15 | 3 minutes is 0:15, 16 minutes is 0:30 | must | unit |
| T10 | Employee | Starts just before midnight | The day of the start, on their own clock * | | unit |
| T11 | Employee | Starts and stops from a task | The same timer, on that task | | E11 |
| T12 | Employee | Works elsewhere in Odoo | Sees the timer in the top bar and can stop it there | | E10 |
| T13 | Employee | Stops a colleague's timer over RPC | Refused | must | unit |
| T14 | Employee | Chooses a project of another company after the start | The hours are of the employee there | must | unit |
| T15 | Employee | Stops when the task went to another project | The hours are on the project it is in now | must | unit |
| T16 | Employee | Starts, or stops, on a day that is approved | No start; stopping asks for another day and names the project and hours, then shows the week of that day | must | unit, js, E27 |
| T17 | Employee | Uses it on a phone | The whole screen, every project can be chosen | must | js, E22 |
| T18 | Anybody | Sends hours that are no number over RPC | Refused, no error in the log | | unit |
| T19 | Employee | Is asked how long it was after a long time | Sees the project and task; can discard, which asks first | must | js |
| T20 | Employee | Stops on an approved day | The nearest open day up to today is proposed, or none; never one that is still to come * | must | unit, js |
| T21 | Employee | Types a description and stops on a slow connection | Stop waits for it: the hours have the description | must | js, E35 |
| T22 | Employee | Stops on an approved day, on a phone | The day is shown with its weekday, and is the one that opens after it | must | js, E38 |
| T23 | Employee | Clicks twice on Start or Stop | One start or stop, and no word about another tab | | js |

## Approving

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| A01 | Approver | Opens Approve | Everybody they approve, with hours, contract, difference and what waits | must | unit, E13 |
| A02 | Approver | Approves a week | Locked, with who and when; the employee sees it | must | unit, E14, E15 |
| A03 | Approver | Approves for somebody who is not theirs | Refused | must | http |
| A04 | Approver | Approves their own hours | Refused, except an Administrator * | must | unit |
| A05 | Manager | Is the manager of somebody without an approver | Can approve; not when another approver is set | must | unit |
| A06 | Approver | Approves on a screen that is old | Not approved, named; the others are | must | unit, E14 |
| A07 | Approver and employee | Approve and type at the same moment | Never approved hours the approver did not see, never open hours in a closed week | must | both |
| A08 | Approver | Selects entries in the list and approves | Those are locked, the week stays open | | unit, E19 |
| A09 | Approver | Reopens | Open again; stays in the history | must | unit, E17 |
| A10 | Employee, or approver of somebody else | Reopens | Refused | must | http, E18 |
| A11 | Approver | Approves on Friday | Closed up to today, the weekend stays open * | | unit |
| A12 | Approver | Approves somebody with nothing filled in | Nothing happens * | | unit |
| A13 | Approver | Works in another company | Sees nobody there, approves nobody there | must | unit |
| A14 | Approver | Reopens a week with invoiced hours in it | Those stay approved, the rest opens, hours can be added | must | unit |
| A15 | Approver | Has people in companies with another first day of the week | Everybody by the week of their own company | | unit |
| A16 | Administrator | Looks for who has no approver | A filter; a click on the name opens the employee | | unit, E29 |
| A17 | Approver | Goes on after "not approved, the hours were changed" | The message names the week, and goes with it | | E14 |
| A18 | Approver | Has people with only entries of 0 hours, as Odoo makes for its own projects | Nothing waits and no week closes; with real hours they go along * | must | unit |
| A19 | HR | Chooses an approver who misses the right, or does not work in the company of the employee | Everybody of the company can be found; saving says what is wrong | must | unit, E31 |
| A20 | Approver | Looks for who is missing hours | A filter with the number: less than the contract up to today * | must | unit, E32 |
| A21 | Approver | Has a partly approved week | Can approve it again | must | unit |
| A22 | Approver | Reopens a week in which all hours are invoiced | Nothing changes, and it says they stay approved; otherwise how many stay * | must | unit, js |
| A23 | Approver | Comes back to Approve with Back, or reloads | The week, filter and search are still there | must | E36 |

## The lock

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| L01 | Anybody | Changes, moves or deletes approved hours, in a list or over RPC | Refused | must | http, E16 |
| L02 | Anybody | Adds or moves hours into an approved period | Refused | must | http, E16 |
| L03 | Employee | Does so through a task | Refused, the task is not changed | must | unit, E16 |
| L04 | Employee | Does so by importing a file | Refused, with the line | must | unit |
| L05 | Anybody | Writes the state, who or when by hand, at create or with a key in the context | Refused | must | http |
| L06 | Our own code | Writes approved hours with superuser rights | Refused | must | unit |
| L07 | Project manager | Moves a task to another project | Approved hours stay on the project they were made for | must | unit |
| L08 | Employee | Copies approved hours to an open day | An open entry | | unit |
| L09 | HR | Deletes an employee with approved hours | Refused | must | unit |
| L10 | HR | Approves or cancels leave in an approved week | Works, with the entries Odoo makes of leave | must | unit |

## Hours against the contract

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| C01 | Employee | Looks at the week | Contract hours per day and week, and the difference | must | unit, E09 |
| C02 | Part-timer | The same | Their own days | must | unit |
| C03 | Employee | Had a day off or a closing day | That day asks nothing | must | unit |
| C04 | Employee | Time off makes timesheet entries | Not counted twice | must | unit |
| C05 | Employee | Lives in another time zone | Their own days | must | unit |
| C06 | Employee | Started or left in the middle of the week | Only the days of the contract | must | unit |
| C07 | Employee | Has flexible hours, or none set | Hours per day of the calendar; nothing to compare | | unit |
| C08 | Employee | Gets other working hours, fixed or flexible | The weeks before keep what they had | must | unit |
| C09 | Employee | Has no contract dates | By their versions, nothing before the first | must | unit |
| C10 | Employee | Has flexible hours and a day off | One day less | | unit |
| C11 | Employee | Was off, and got other working hours after that | The day off still counts | must | unit |
| C12 | Employee | Has flexible hours and half a closing day | Half a day less | | unit |

## Reminders

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| R01 | Company | Installs the app | No mail | must | unit |
| R02 | Employee | Missed hours last week | One mail, their language, with the hours and a link | must | unit; the link: E20 |
| R03 | Employee | Filled in everything, was off, or is approved | No mail | must | unit |
| R04 | Approver | Has people waiting | One mail with everybody | must | unit |
| R05 | Job | Runs twice, or two at once | One mail | must | both |
| R06 | Company | Every month, 3 days after the end | On the 3rd, at 8:00 of the company | must | unit |
| R07 | Company | Turns it on today | No mail about last week * | must | unit |
| R08 | Company | Has another company with it off | Nothing there | must | unit |
| R09 | Job | Was down for weeks | One mail about all days since the last one, 31 at most * | | unit |
| R10 | Job | One company fails | The others get theirs | must | unit |
| R11 | Reader | Has a user with the same address as the employee | One message, counted where it leaves the server | must | unit |
| R12 | Reader | Works for two companies | The link opens the company it is about | must | unit, E28 |
| R13 | Administrator | Has people nobody can approve | They are in the mail to the Administrators | must | unit |
| R14 | Company | Starts the week on Sunday | Reminders count from Sunday | | unit |
| R15 | Administrator | Changes who the mail template is for | Still one mail, to who it is about | | unit |
| R16 | Company | Changes the first day of the week | No day falls between two reminders | | unit |
| R17 | Approver | Has people with only entries of 0 hours | No mail | | unit |
| R18 | Company | Changes the settings while a mail is still to come, or after it went | The period that waits is still mailed, and no days twice * | must | unit |
| R19 | Company | Changes to a shorter wait after a long one | The weeks between are in the next mail * | must | unit |
| R20 | Company | Turns it off, changes it, and turns it on | No days twice, and none from before it was turned on * | must | unit |

## Invoicing (pan_timesheets_sale)

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| I01 | Company | Leaves the option off | As Odoo does | must | unit |
| I02 | Salesperson | Invoices with the option on | Only approved hours, and only those are on the invoice | must | unit |
| I03 | Approver | Approves the rest later | The next invoice has the rest, nothing twice | must | unit |
| I04 | Company | Turns it on with old invoices | No credit for hours invoiced before | must | unit |
| I05 | Approver | Reopens invoiced hours | Refused; after cancelling the invoice it works | must | unit |
| I06 | Salesperson | Moves approved hours to another order item | Works; an employee cannot | | unit |
| I07 | Company | Has another company with it off | That one invoices everything | must | unit |
| I08 | Company | Credits a part, then turns the option on | Nothing to credit again | must | unit |
| I09 | Approver | Reopens after a part was credited | Refused when less would be approved than invoiced | must | unit |
| I10 | Salesperson | Sees less delivered than was worked | The order says how many hours wait for approval | | unit, E33 |
| I11 | Employee, salesperson | Links hours to an invoice by hand, over RPC or with a default in the context | Refused | must | unit |
| I12 | Employee | Writes other fields around invoicing over RPC: order, order item, kind of invoicing, company, amount | Open hours are never invoiced | must | unit |
| I13 | Salesperson | Cancels an invoice, has the hours opened and changed, and posts the same invoice again | The changed hours are not on it; approved again, they are invoiced once | must | unit |
| I14 | Salesperson | The same after a part was credited | Delivered is never less than invoiced | must | unit |
| I15 | Salesperson | May not read the hours of everybody | Sees the number on the order as plain text; a link for who may read all of them | must | unit, E33 |
| I16 | Employee | Has invoiced hours, approved or not | The lock says Invoiced | | unit |
| I17 | Salesperson | Invoices, raises or lowers a quantity, credits, cancels, posts again, uses a period, with open hours around | The numbers of Odoo without those hours | must | unit: the table |
| I18 | Salesperson | The same with hours that were invoiced and are open now, also from before the installation | They count up to what they were invoiced for | must | unit: the table |
| I19 | Approver | Opens approved hours that are on no invoice, while the order has more invoiced than delivered | Works; only hours on an invoice that counts stay approved | must | unit |
| I20 | Approver | Opens hours on a product invoiced by hand or by milestone | Works; they do not wait for approval on the order either | must | unit |
| I21 | Employee | Moves hours of a cancelled invoice to another order | They are new there; the first invoice posted again does not count for the second | must | unit |
| I22 | Salesperson | Cancels an invoice with hours that are open | They wait for approval again on the order | | unit |
| I23 | Salesperson | Creates an invoice while all hours wait for approval | Says how many hours wait; otherwise the message of Odoo | must | unit, E33 |
| I24 | Company | Installs this with credited invoices for a period or a lower quantity | Only hours that fit those invoices are marked; an order that is not certain is in the log | must | unit |
| I25 | Anybody | Does all of this in a random order | The numbers of Odoo after every step; open hours never on a new invoice, approved ones once | must | unit: 4 series on every run, more by hand |
| I26 | Employee | Uses the timer again after an entry of today was put on another order | A new entry, on the order of the task | must | unit |

## The timer with keys and other apps

Browser: `tools/e2e/timer.cjs`. K30 to K33 need `pan_field_service`, which is not in CI: run by hand with both installed.

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| K01 | Employee | Opens the timer | The project most used in the last five entries | | unit, e2e |
| K02 | Employee | Presses Enter in the timer | It starts, and stops | | js, e2e |
| K03 | Employee | Presses the letter of a line in My Week | The timer starts and stops there | | js, e2e |
| K04 | Employee | Shift and the letter | 15 minutes more today, or the rounding of the company; not over 24 hours | | unit, js, e2e |
| K05 | Employee | Types a letter in a field | Only text; Escape leaves the field | must | js, e2e |
| K06 | Employee | Turns the letters off | They stay off in this browser | | js, e2e |
| K10 | Employee | Starts and stops on a ticket | Hours on the ticket, its project and task; its name in the top bar; one Start on the form | must | unit, e2e |
| K11 | Employee | Works on two tickets of one task | An entry each | must | unit |
| K12 | Anything | Ends the timer of a user | The hours are written | must | unit |
| K13 | Anything | Ends one that cannot be written | It waits for its user and stands still | must | unit |
| K14 | Employee | The ticket goes to another project while the timer runs | The hours go where the ticket is | must | unit |
| K15 | Employee | The ticket is deleted while the timer runs | The time stays, on the project and task | must | unit |
| K16 | Employee | Starts on a ticket that is not theirs to see, or on another record, over RPC | Refused | must | unit, http |
| K17 | Approver | Approves hours on a ticket | Locked on the ticket too | must | unit |
| K18 | Admin | Uninstalls with a timer on a ticket | The hours are written | must | unit, ci |
| K20 | Employee | Has the timer of the OCA (`hr_timesheet_time_control`) installed too | One Start, ours | must | unit |
| K21 | Employee | Had one of the OCA's running | It can be stopped, and ours adds nothing to it | must | unit |
| K22 | Employee | Stops ours next to it | The hours have their start time | | unit |
| K23 | Employee | Changes the entries of a cell with a running one of the OCA | It stays | must | unit |
| K24 | Employee | Checks in and out, with the setting on | The timer starts and stops; the hours of the attendance, so without lunch | | unit, e2e |
| K25 | Company | Leaves the setting off | Nothing happens | must | unit |
| K26 | Employee | Never wrote hours, checks in and out | The hours go to the internal project | must | unit |
| K27 | Employee | Checks out on an approved day, after 10 hours, or on a closed project | The check out goes on, the timer stands still and asks later | must | unit |
| K28 | Employee | Has no user or no timesheets | Only the attendance | must | unit |
| K29 | Anybody | Something in the timer fails | They get in and out | must | unit |
| K30 | Technician | Runs the clock of a work order next to the timer | The timer stands still meanwhile: no hour twice | must | unit, by hand |
| K31 | Technician | Starts the timer while a work order runs | Refused, with the name of the order | must | unit, by hand |
| K32 | Approver | Approves hours of a work order | The time on the order is locked too | must | unit, by hand |
| K33 | Technician | Stops a work order on a day that is approved | The hours go to the nearest open day, and the order says so (Field Service from 19.0.1.9.0) | must | by hand |
| K35 | Manager | Opens Odoo's hours against attendance | Approved and open hours both count | | unit |
| K36 | Employee | Uses a badge at the kiosk | As in the top bar | must | http |
| K38 | Employee | Changes projects between check in and check out | Lunch comes off once | must | unit |
| K39 | Employee | Forgot to check out yesterday, and works today | Yesterday's timer waits for an answer, today's hours are written on the project of the timer | must | unit |
| K42 | Employee | Types hours while an old timer waits, then checks out | Only what is missing is added | must | unit |
| K43 | Employee | Checks out on a day approved meanwhile, or after more than 10 hours, while an old timer waits | A message with the day and the hours | must | unit |
| K44 | Employee | Forgot to check out, Odoo or the office did | The timer ended then; the next check in starts a new one | must | unit |
| K45 | Employee | Answers yesterday's timer after checking in | Today's timer goes on from the check in | must | unit |
| K46 | Employee | Started the timer just before the check in | Lunch comes off all the same | must | unit |
| K47 | Technician | Checks out while an old timer waits and a work order's clock ran | No hour twice | must | unit, with Field Service by hand |
| K40 | Employee | Moves hours into an approved week by the start time of the OCA | Refused | must | unit |
| K41 | Approver | Has the Approve or Merge dialog open, and another user calls it over RPC | Refused: not read, not changed | must | unit |
| K37 | Company | Looks for the setting | With the timer, in Timesheets | | e2e |

## Billing rate and leaderboard (pan_timesheets_sale)

The checks B21 to B29 are in tools/e2e/billing.cjs.

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| B01 | Company | Leaves both settings off | Nothing on the screen, nothing sent | must | unit, js, B21 |
| B02 | Employee | Opens My Week, types hours | Billable and total hours of the month, right after saving too | must | unit, js, B24 |
| B03 | Employee | Is below or at the target | Percentage red, green from 100; 99.9 is 99 * | must | unit, js |
| B04 | Employee | Has hours invoiced by time, at a fixed price, on milestones or by hand, and time off | All of those are billable, time off is not; approved or not both count, and the approved part is shown * | must | unit |
| B05 | Employee | Looks at a week over two months | The month of today, on their own clock, or that of most of its days; the month is named * | must | unit |
| B06 | Company | Writes days | Target and hours in days | must | unit |
| B07 | HR officer | Sets the target on the employee, tab Settings | Kept; an employee or approver cannot read or change it; below 0 or above 744 hours is refused | must | unit, B23 |
| B08 | HR officer | Sets the targets of many at once | One list, only companies that use it | must | unit, B22 |
| B09 | Employee | Looks at a past month after the target changed | Against the target of now: no history is kept * | | unit |
| B10 | Approver | Opens the week of an employee | The week, without their billing rate | must | unit |
| B11 | Company | Turns the indicators off and on again | The leaderboard stays off | must | unit |
| B12 | Employee | Asks the server for the leaderboard while it is off | Refused, no name or hours of others | must | unit, B25 |
| B13 | Employee | Opens the leaderboard | By rate or by all hours, with a tip; of others only name, picture and hours * | must | unit, js, B26 |
| B14 | Employee | Works for two companies, or lost one | Only people of the company of their own employee record, and only while they have access to it | must | unit |
| B15 | Company | Archives somebody | Not in the leaderboard | | unit |
| B16 | Employee | Has the same rate as a colleague | By name, the same every time | | unit |
| B17 | Company | Changes the tips | Another one each day, in the language of the reader; none when the list is empty | | unit, B28 |
| B18 | Employee | Works with 200 others | No more queries with more people | must | unit. By hand, once, 221 people and 109,000 entries: the week 30 ms more, the leaderboard 45 ms |
| B19 | Portal user | Calls it | Refused | must | http |
| B20 | Employee | Uses a phone | Fits, the leaderboard too | must | js, B27 |
| B30 | Accountant | Reverses an invoice and creates a new one, after it was cancelled, its hours opened and it was posted again | Its hours go along to the new invoice and are not invoiced twice | must | unit: the table |
| B31 | Salesperson | May read all hours but has no rights on projects, clicks the hours that wait on the order | The list opens | must | unit |

## Around it

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| X01 | Manager | Reports by employee, project or task | Approved and open apart | must | unit |
| X02 | Portal user | Calls our methods | Refused | must | http |
| X03 | Admin | Uninstalls with a timer running and approved weeks | Clean; the hours of the timer are written, also on an approved day, and all hours stay | must | unit, ci |
| X04 | Anybody | Opens every screen | No error in the browser | must | E24, E25 |
| X05 | Dutch user | Uses it | Everything in Dutch | | unit: no text without Dutch. The week, Approve and the list looked at in Dutch, once |
| X06 | Approver | Opens a week with 100 employees | Within two seconds | must | unit: more people, no more queries. By hand, once, 103 people: 1.1 s the first time from the menu, 0.3 s after |
| X07 | Blind user | Uses the week with a screen reader | Can read and fill in | | todo; names and roles are there |
| X08 | Admin | Moves an Enterprise database here | Nothing lost | must | todo: Migrate's part |
| X09 | Employee | Reads the mail in Outlook, Gmail, a phone | Looks right | | todo |
| X10 | Admin | Uninstalls only the Sales part | All hours are delivered again | must | unit |
| X11 | Admin | Uninstalls with a timer somebody forgot | An entry of 0 hours that names the start, and a line in the log; nothing invented on an order * | must | unit |

# Open Timesheets

Written by an AI agent of Pantalytics, not reviewed by a human.

Repository odoo-open-timesheets, branch `claude/parity-timesheets`, commit 742a8b6. No pull request made. Nothing was released before, so there is no migration script.

**What is there**
- `pan_timesheets` 19.0.1.0.0: week grid, phone layout, timer, approval with a lock, reminders, contract hours, analysis.
- `pan_timesheets_sale` 19.0.1.0.0: invoice approved hours only, per company. Decisions are in docs/DESIGN.md, scenarios in docs/SCENARIOS.md.

**What ran** (on 742a8b6)
- tools/ci_test.sh, by the builder and again on a clean copy: alone 129 tests, with Sales 164, 0 failed; uninstall clean in both. JavaScript 36 and 9.
- Browser script: 38 of 38, by the builder only.
- Invoicing, 1,649 random series with new seeds on a clean copy. 670 general ones: hours still open were never put on an invoice, no hours were invoiced twice, approved hours could always be invoiced. 979 compared with plain Odoo: two kinds of difference, both below.
- 4 review rounds. Round 4 found 1 high (hours of another period billed twice) and 3 medium. All fixed, plus one money error the new random test found. No fresh reviewer after these last fixes; round 5 was not used.

**Where invoicing differs from plain Odoo, left as it is** (each is one found series)
1. 8 hours invoiced as 10, 1 credited, that credit note cancelled, then invoice all: Odoo invoices the 8 hours again (18 in total), ours corrects to 8.
2. An invoice that was cancelled, opened, approved and posted again, then a credit note on another invoice of the order, then an invoice for the first period: ours puts the credited hour on it, Odoo makes none. The total stays at the hours worked, only the period is another.

**Not proven:** a screen reader (X07), moving an Enterprise database (X08, for Migrate), real mail programs (X09).

**For Migrate:** the table with the place of every Enterprise column is in docs/DESIGN.md. Stop running timers before the move.

**Choices that can be overruled**
1. With approved hours only: open hours are never invoiced, approved hours can always be invoiced, and only then the exact number.
2. A week that is invoiced in full does not reopen: forgotten hours go on another day.
3. Copy last week skips days the person does not work, and says so.
4. A timer forgotten for over 10 hours writes 0 hours at uninstall, with a note.
5. Every internal user can be chosen as approver; saving names the right that is missing.
6. Reminders catch up at most 31 days.
7. X and Escape in the list of entries discard without asking; Back and leaving the week do ask.

**Why this is a file:** the session that built this could not message the session that merges: `send_message` was refused with `elevated_session_untrusted_device`.

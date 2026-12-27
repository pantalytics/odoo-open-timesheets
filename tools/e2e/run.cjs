// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
// The app in a browser, as the people who use it. Needs a running Odoo with pan_timesheets and
// pan_timesheets_sale, admin/admin, time in hours. SHOTS=/some/folder keeps the pictures of docs/screens.
const {BASE, RUN, Session, check, done, open, quit} = require("./lib.cjs");
const {seed} = require("./seed.cjs");

const seats = [];
async function sit(login, options) {
    const seat = await open(login, options);
    seats.push(seat);
    return seat;
}
const shot = async (seat, name) => {
    await seat.settle();
    if (process.env.SHOTS) {
        await seat.page.screenshot({path: `${process.env.SHOTS}/${name}.png`});
    }
};
const text = async (seat, selector) => (await seat.page.locator(selector).first().innerText()).trim();
const saved = (seat) => seat.page.waitForResponse((r) => r.url().includes("/pan.timesheet.week/"));
const wide = (seat) => seat.page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);

(async () => {
    const s = await seed();
    const {Ann, Bob, Boss, Cleo, Eve, Max} = s.people;
    const line = (values) => ["project_id", "=", s.project, ...values].slice(0, 3);
    const hoursOf = async (person, date, task) => {
        const domain = [line([]), ["employee_id", "=", person.employee], ["date", "=", date]];
        task && domain.push(["task_id", "=", task]);
        const lines = await s.admin.call("account.analytic.line", "search_read", [domain, ["unit_amount"]]);
        return lines.map((l) => l.unit_amount).sort().join();
    };
    const row = (seat, name) => seat.page.locator(".pan_week_row", {hasText: `${name} ${RUN}`});
    const cell = (seat, name, column) => row(seat, name).locator(`[data-column="${column}"]`);
    const type = async (seat, name, column, value) => {
        const answer = saved(seat);
        await cell(seat, name, column).fill(value);
        await cell(seat, name, column).press("Tab");
        await answer;
        await seat.settle(100);
    };

    // The week

    const ann = await sit(Ann.login);
    await check("E01", "My Week opens with last week's lines ready to type in", async () => {
        await ann.go("odoo/my-week");
        await row(ann, "Design").waitFor();
        return (await ann.page.locator(".pan_week_row").count()) === 2;
    });
    await check("E02", "7:30, 1.5 and 2,25 are saved and added up", async () => {
        await type(ann, "Design", 0, "7:30");
        await type(ann, "Build", 0, "1.5");
        await type(ann, "Build", 1, "2,25");
        const totals = [await text(ann, ".pan_grand_total"), await hoursOf(Ann, s.day(0)), await hoursOf(Ann, s.day(1))];
        return totals.join(" ") === "11:15 1.5,7.5 2.25" || totals;
    });
    await check("E03", "the keyboard: arrows, Enter, and Escape puts the old value back", async () => {
        await cell(ann, "Build", 0).focus();
        await ann.page.keyboard.press("ArrowRight");
        await ann.page.keyboard.press("ArrowDown");
        const at = await ann.page.evaluate(() => [document.activeElement.dataset.row, document.activeElement.dataset.column].join());
        await ann.page.keyboard.type("9");
        await ann.page.keyboard.press("Escape");
        await ann.settle();
        return (at === "1,1" && (await cell(ann, "Design", 1).inputValue()) === "") || at;
    });
    await check("E04", "abc and 25 hours are not saved, stay in the cell and say why", async () => {
        const said = [];
        for (const value of ["abc", "25"]) {
            await cell(ann, "Design", 2).fill(value);
            await cell(ann, "Design", 2).press("Tab");
            await ann.settle();
            said.push(await cell(ann, "Design", 2).inputValue(), await cell(ann, "Design", 2).getAttribute("title"));
        }
        const left = await hoursOf(Ann, s.day(2));
        said.push((await row(ann, "Design").locator(".pan_row_reason").innerText()).replace(/^\S+ \d+: /, ""));
        await shot(ann, "wrong");
        await cell(ann, "Design", 2).fill("");
        await cell(ann, "Design", 2).press("Tab");
        await ann.settle();
        const wanted = "abc,Type hours as 7:30 or 7.5,25,At most 24:00 a day,At most 24:00 a day";
        return (left === "" && said.join() === wanted) || [left, said];
    });
    await check("E05", "two entries in a cell, with descriptions", async () => {
        await cell(ann, "Build", 1).focus();
        await row(ann, "Build").locator(".pan_cell_more").nth(1).click();
        await ann.dialog().locator(".pan_entry_add").click();
        await ann.dialog().locator(".pan_entry_value").nth(1).fill("0:45");
        await ann.dialog().locator(".pan_entry_name").nth(1).fill("Call");
        await shot(ann, "entries");
        await ann.page.keyboard.press("Enter");
        await ann.settle();
        const now = [await cell(ann, "Build", 1).innerText(), await hoursOf(Ann, s.day(1))];
        return (now[0].startsWith("3:00") && now[1] === "0.75,2.25") || now;
    });
    await check("E06", "an old tab does not overwrite", async () => {
        const old = await sit(Ann.login);
        await old.go("odoo/my-week");
        await type(ann, "Design", 0, "6");
        await type(old, "Design", 0, "3");
        await old.page.locator(".o_notification").first().waitFor();
        const now = [await cell(old, "Design", 0).inputValue(), await hoursOf(Ann, s.day(0), s.design)];
        return now.join() === "6:00,6" || now;
    });
    await check("E07", "Copy Last Week fills the empty days, can be undone, and twice makes no doubles", async () => {
        const days = async () => [await hoursOf(Ann, s.day(0)), await hoursOf(Ann, s.day(1)), await hoursOf(Ann, s.day(3))].join(" ");
        const before = await days();
        const note = (words) => ann.page.locator(".o_notification", {hasText: words});
        await ann.page.click(".pan_copy");
        await note("Entries copied: 6").getByRole("button", {name: "Undo"}).click();
        await note("Entries copied").waitFor({state: "detached"});
        await ann.settle();
        const undone = await days();
        // One of the copied cells is changed, and a second copy finds nothing: Undo stays and leaves that one.
        await ann.page.click(".pan_copy");
        await note("Entries copied: 6").waitFor();
        await type(ann, "Design", 4, "5");
        await ann.page.click(".pan_copy");
        await note("Entries copied: 0. Not copied, the day has hours: 10").waitFor();
        await note("Entries copied: 6").getByRole("button", {name: "Undo"}).click();
        await note("Entries kept, they were changed: 1").waitFor();
        const partly = [await days(), await hoursOf(Ann, s.day(4))].join(" ");
        await type(ann, "Design", 4, "");
        await ann.page.click(".pan_copy");
        await note("Entries copied: 6").waitFor();
        await ann.page.click(".pan_copy");
        await note("Entries copied: 0. Not copied, the day has hours: 10").first().waitFor();
        const now = await days();
        return (undone === before && partly === `${before} 5` && now === `${before}2,6`) || [before, undone, partly, now];
    });
    await check("E08", "Add a Line: a project and a task, and type on: the line and the field stay where they are", async () => {
        const task = await s.admin.create("project.task", {name: `A Test ${RUN}`, project_id: s.project});
        await ann.page.click(".pan_add");
        await ann.dialog().locator(".pan_line_project input").fill(`Website ${RUN}`);
        await ann.page.locator(".o-autocomplete--dropdown-item", {hasText: `Website ${RUN}`}).first().click();
        await ann.dialog().locator(".pan_line_task input").fill(`A Test ${RUN}`);
        await ann.page.locator(".o-autocomplete--dropdown-item", {hasText: `A Test ${RUN}`}).first().click();
        await ann.dialog().locator(".modal-footer .btn-primary").click();
        await ann.page.locator(".pan_week_row").last().locator("input:focus").waitFor();
        await cell(ann, "A Test", 2).focus();
        for (const hours of ["1", "0:30", "0:15"]) {
            await ann.page.keyboard.type(hours);
            await ann.page.keyboard.press("Tab");
            await ann.settle(400);
        }
        const now = [await hoursOf(Ann, s.day(2), task), await hoursOf(Ann, s.day(3), task), await hoursOf(Ann, s.day(4), task)];
        now.push((await ann.page.locator(".pan_week_row").last().innerText()).includes("A Test"));
        return now.join() === "1,0.5,0.25,true" || now;
    });
    await check("E26", "without a connection the hours stay, are asked about, and go when it is back", async () => {
        const seat = await sit(Cleo.login);
        await seat.go("odoo/my-week");
        await seat.context.setOffline(true);
        await cell(seat, "Design", 1).fill("7u30");
        await cell(seat, "Design", 1).press("Enter");
        await seat.page.locator("input.pan_cell_wrong[title='Not Saved']").waitFor();
        await seat.page.click("button[title='Next Week']");
        const said = await seat.dialog().innerText();
        await seat.dialog().getByRole("button", {name: "Stay"}).click();
        const kept = await cell(seat, "Design", 1).inputValue();
        const before = await hoursOf(Cleo, s.day(1));
        const answer = saved(seat);
        await seat.context.setOffline(false);
        await answer;
        await seat.settle();
        const now = [kept, before, await cell(seat, "Design", 1).inputValue(), await hoursOf(Cleo, s.day(1))];
        seat.errors.length = 0; // the browser tells every lost request
        return (said.includes("7u30") && now.join() === "7u30,,7:30,7.5") || [said, now];
    });
    await check("E09", "the contract: 40 hours, and the difference", async () => {
        await shot(ann, "week");
        const now = [await text(ann, ".pan_contract"), await text(ann, ".pan_difference")];
        return (now[0] === "40:00" && /^-?\d+:\d\d$/.test(now[1])) || now;
    });

    // The timer

    await check("E10", "the timer starts from the week, survives a reload and stops in the top bar", async () => {
        const before = await s.admin.count("account.analytic.line", [["employee_id", "=", Ann.employee], ["date", "=", s.today]]);
        await row(ann, "Design").hover();
        await row(ann, "Design").locator(".pan_row_timer").click();
        await ann.settle(2200);
        await ann.page.reload();
        await ann.settle();
        const clock = await text(ann, ".pan_timer_toggle");
        await ann.page.click(".pan_timer_toggle");
        await shot(ann, "timer");
        await ann.page.click(".pan_timer_stop");
        await ann.page.waitForFunction(() => !/\d/.test(document.querySelector(".pan_timer_toggle").innerText));
        const after = await s.admin.count("account.analytic.line", [["employee_id", "=", Ann.employee], ["date", "=", s.today]]);
        return (/^0:00:\d\d$/.test(clock) && after >= before) || [clock, before, after];
    });
    await check("E11", "started on a task, seen in another tab, and discarded after a question", async () => {
        const other = await ann.context.newPage();
        await other.goto(`${BASE}/odoo/my-week`);
        await other.waitForSelector(".pan_week_row");
        const before = await s.admin.count("account.analytic.line", [["employee_id", "=", Ann.employee]]);
        await ann.go(`odoo/project.task/${s.design}`);
        await ann.page.click("button:has-text('Start Timer')");
        await ann.page.waitForSelector("button:has-text('Stop Timer')");
        await other.waitForFunction(() => /\d:\d\d:\d\d/.test(document.querySelector(".pan_timer_toggle").innerText), null, {timeout: 15000});
        await other.click(".pan_timer_toggle");
        await other.click(".pan_timer_discard");
        await other.click(".modal-footer .btn-primary");
        await ann.page.waitForSelector("button:has-text('Start Timer')");
        await other.close();
        return (await s.admin.count("account.analytic.line", [["employee_id", "=", Ann.employee]])) === before;
    });
    await check("E12", "when a timer started is not for the browser to write", async () => {
        const mine = await new Session().login(Ann.login);
        const {timer} = await mine.call("pan.timesheet.timer", "start_timer", [s.project, s.build]);
        const start = new Date(Date.now() - 14 * 3600 * 1000).toISOString().slice(0, 19).replace("T", " ");
        const refused = await s.admin.call("pan.timesheet.timer", "write", [[timer.id], {started_on: start}]).then(() => false, () => true);
        await mine.call("pan.timesheet.timer", "discard_timer", [timer.id]);
        return refused || "The start of a timer can be written over RPC";
    });

    // Approving

    const boss = await sit(Boss.login);
    const person = (seat, who) => seat.page.locator(".pan_person", {hasText: who.name});
    await check("E13", "Approve shows my people only, with what waits", async () => {
        await boss.go(`odoo/approve-timesheets?day=${s.day(-7)}`);
        const names = await boss.page.locator(".pan_person .pan_open").allInnerTexts();
        await shot(boss, "approve");
        return names.join() === [Ann, Bob, Cleo].map((p) => p.name).join() || names;
    });
    await check("E14", "hours that changed since are not approved, the others are", async () => {
        await s.hours("Bob", s.day(-7), 1);
        for (const who of [Ann, Bob]) {
            await person(boss, who).locator("input[type=checkbox]").check();
        }
        await boss.page.click(".pan_approve_all");
        await boss.page.locator(".o_notification", {hasText: Bob.name}).waitFor();
        await person(boss, Ann).locator(".badge").waitFor();
        await boss.page.click("button[title='Next Week']");
        await boss.page.locator(".o_notification", {hasText: Bob.name}).waitFor({state: "detached"});
        // The next week is there first: Previous goes back from what is on the screen.
        await boss.settle();
        await boss.page.click("button[title='Previous Week']");
        await person(boss, Ann).locator(".badge").waitFor();
        const states = [await person(boss, Ann).innerText(), await person(boss, Bob).innerText()];
        return (/Approved/.test(states[0]) && !/Approved/.test(states[1])) || states;
    });
    await check("E15", "the employee sees who approved, and cannot type", async () => {
        await ann.go(`odoo/my-week?day=${s.day(-7)}`);
        const head = await text(ann, ".pan_week_body");
        await shot(ann, "approved");
        return (head.includes("Approved") && head.includes(Boss.name) && !(await ann.page.locator("input.pan_cell_input").count())) || head;
    });
    await check("E16", "approved hours cannot be changed over RPC, nor through the task", async () => {
        const mine = await new Session().login(Ann.login);
        const [id] = await mine.call("account.analytic.line", "search", [[["employee_id", "=", Ann.employee], ["date", "=", s.day(-7)]]]);
        const tries = [
            mine.call("account.analytic.line", "write", [[id], {unit_amount: 9}]),
            mine.call("account.analytic.line", "unlink", [[id]]),
            mine.call("project.task", "write", [[s.design], {timesheet_ids: [[1, id, {unit_amount: 9}]]}]),
            mine.call("account.analytic.line", "create", [[{project_id: s.project, task_id: s.design, date: s.day(-6), unit_amount: 1}]]),
        ];
        const said = await Promise.all(tries.map((t) => t.then(() => "done", () => "refused")));
        return said.every((x) => x === "refused") || said;
    });
    await check("E17", "Reopen, by the approver", async () => {
        await person(boss, Ann).locator(".pan_open").click();
        await boss.page.click(".pan_reopen");
        await boss.page.locator(".modal-footer .btn-primary").click({timeout: 3000}).catch(() => {});
        await boss.page.waitForSelector(".pan_approve");
        const title = await text(boss, ".o_breadcrumb");
        return title.includes(Ann.name) || title;
    });
    await check("E18", "another approver sees nobody of mine and approves nobody", async () => {
        const eve = await new Session().login(Eve.login);
        const team = await eve.call("pan.timesheet.week", "get_team", [s.day(-7)]);
        const mine = team.people.filter((p) => [Ann, Bob, Cleo].some((x) => x.employee === p.id));
        const said = await eve.call("pan.timesheet.week", "reopen_week", [s.day(-7), Cleo.employee]).then(() => "done", () => "refused");
        return (!mine.length && said === "refused") || [mine, said];
    });
    await check("E19", "selected entries in the list, with a question first", async () => {
        const max = await sit(Max.login);
        await max.go("odoo/action-hr_timesheet.timesheet_action_all");
        await max.page.fill(".o_searchview_input", Cleo.name);
        await max.page.locator(".o_searchview_autocomplete .o-dropdown-item", {hasText: "Employee"}).first().click();
        await max.page.locator(".o_data_row", {hasText: Cleo.name}).first().waitFor();
        await max.page.locator(".o_data_row .o_list_record_selector input").first().check();
        await max.page.locator(".o_control_panel button", {hasText: "Approve"}).click();
        await shot(max, "approve-entries");
        await max.dialog().locator(".modal-footer .btn-primary").click();
        await max.page.locator(".o_data_row .badge", {hasText: "Approved"}).first().waitFor();
    });
    await check("E20", "the link in a mail opens the week after signing in", async () => {
        const seat = await sit(null);
        await seat.go(`odoo/my-week?day=${s.day(-7)}`);
        await seat.page.fill("#login", Bob.login);
        await seat.page.fill("#password", Bob.login);
        await seat.page.click("button[type=submit]");
        await seat.page.waitForSelector(".pan_week_row");
        return seat.page.url().includes(s.day(-7)) && (await text(seat, ".pan_grand_total")) === "36:00";
    });

    await check("E27", "a timer whose day was approved goes to an open day before it, whose week is shown, and none starts there", async () => {
        const seat = await sit(Cleo.login);
        const mine = await new Session().login(Cleo.login);
        const his = await new Session().login(Boss.login);
        await s.hours("Cleo", s.day(0), 1);
        await mine.call("pan.timesheet.timer", "start_timer", [s.project, s.build]);
        const [{seen}] = (await his.call("pan.timesheet.week", "get_team", [s.today])).people.filter((p) => p.id === Cleo.employee);
        await his.call("pan.timesheet.week", "approve_week", [s.today, [{id: Cleo.employee, seen}]]);
        await seat.go("odoo/my-week");
        await seat.page.click(".pan_timer_toggle");
        await seat.page.click(".pan_timer_stop");
        await seat.dialog().getByText("Which day?").waitFor();
        const place = await seat.dialog().locator(".pan_timer_place").innerText();
        await seat.dialog().locator(".modal-footer .btn-primary").click();
        await seat.page.waitForFunction(() => !/\d/.test(document.querySelector(".pan_timer_toggle").innerText));
        const left = await mine.call("pan.timesheet.timer", "get_timer");
        const later = await s.admin.count("account.analytic.line", [["employee_id", "=", Cleo.employee], ["date", ">", s.today]]);
        const before = await hoursOf(Cleo, s.day(-1));
        await seat.page.waitForURL((url) => url.search.includes(s.day(-7)));
        const said = await mine.call("pan.timesheet.timer", "start_timer", [s.project]).then(() => "started", (e) => e.message);
        await seat.go("odoo/my-week");
        const plays = await seat.page.locator(".pan_row_timer").count();
        const ok = !left && !later && before && place.includes(`Build ${RUN}`) && said.includes("are approved") && !plays;
        return ok || [left, later, before, place, said, plays];
    });
    await check("E28", "the link of a mail opens the company it is about", async () => {
        const second = await s.admin.create("res.company", {name: `Second ${RUN}`, pan_week_start: "1"});
        await s.admin.call("res.users", "write", [[Eve.user], {company_ids: [[4, second]]}]);
        await s.admin.create("hr.employee", {name: `Eve There ${RUN}`, user_id: Eve.user, company_id: second});
        const seat = await sit(Eve.login);
        await seat.go("odoo/my-week");
        const here = await text(seat, ".o_switch_company_menu, .o_menu_systray");
        await seat.go(`odoo/my-week?day=${s.day(-7)}&company=${second}`);
        const body = await seat.page.locator(".o_web_client").innerText();
        return (!here.includes("Second") && body.includes(`Second ${RUN}`) && !seat.page.url().includes("company=")) || [here, seat.page.url()];
    });
    await check("E29", "the Administrator finds who has no approver", async () => {
        const seat = await sit("admin");
        await seat.go(`odoo/approve-timesheets?day=${s.day(-7)}`);
        await seat.page.click(".pan_filter_no_approver");
        await seat.settle();
        const names = await seat.page.locator(".pan_person .pan_open").allInnerTexts();
        await person(seat, Max).locator(".pan_open").click();
        await seat.page.locator(".o_form_view [name=name] input, .o_form_view [name=name] textarea").first().waitFor();
        const opened = await seat.page.locator(".o_breadcrumb").innerText();
        // On the tab where the approver is.
        await seat.page.locator("[name=pan_timesheet_approver_id]").waitFor();
        const ok = names.includes(Max.name) && !names.includes(Bob.name) && opened.includes(Max.name);
        return ok || [names, opened];
    });

    await check("E30", "Back gives the week that was left, on Approve and in My Week", async () => {
        const seat = await sit(Max.login);
        await seat.go("odoo/approve-timesheets");
        await seat.page.click("button[title='Previous Week']");
        await seat.page.waitForURL((url) => url.search.includes(s.day(-7)));
        await seat.page.click("button[title='Previous Week']");
        await seat.page.waitForURL((url) => url.search.includes(s.day(-14)));
        await seat.settle();
        const left = await text(seat, ".pan_period");
        await person(seat, Bob).locator(".pan_open").click();
        await seat.page.locator(".pan_week_employee").waitFor();
        await seat.settle();
        await seat.page.goBack();
        await seat.page.locator(".pan_team_search").waitFor();
        await seat.settle();
        const back = await text(seat, ".pan_period");
        await seat.go("odoo/my-week");
        await seat.page.click("button[title='Previous Week']");
        await seat.page.waitForURL((url) => url.search.includes(s.day(-7)));
        await seat.settle();
        const mine = await text(seat, ".pan_period");
        await seat.page.click(".o_menu_toggle, .o_navbar_apps_menu button");
        await seat.page.locator(".o_app", {hasText: "Project"}).first().click();
        await seat.page.locator(".pan_week").waitFor({state: "detached"});
        await seat.settle();
        await seat.page.goBack();
        await seat.page.locator(".pan_week_body").waitFor();
        await seat.settle();
        const again = await text(seat, ".pan_period");
        // And from the menu it is this week.
        await seat.page.locator(".o_menu_sections").getByText("My Week").first().click();
        await seat.page.waitForURL((url) => url.search.includes(s.day(0)));
        return (back === left && again === mine) || [left, back, mine, again];
    });
    await check("E36", "Back and a reload keep the filter and the search on Approve", async () => {
        const seat = await sit(Boss.login);
        await seat.go(`odoo/approve-timesheets?day=${s.day(-7)}`);
        await seat.page.click(".pan_filter_missing");
        await seat.page.fill(".pan_team_search", "bob");
        await seat.settle();
        const read = async () => {
            await seat.page.locator(".pan_team_search").waitFor();
            await seat.settle();
            const names = await seat.page.locator(".pan_person .pan_open").allInnerTexts();
            return [names.join(), await seat.page.inputValue(".pan_team_search"), await text(seat, ".btn-group .active")].join();
        };
        const left = await read();
        await person(seat, Bob).locator(".pan_open").click();
        await seat.page.locator(".pan_week_employee").waitFor();
        await seat.settle();
        const url = seat.page.url();
        await seat.page.goBack();
        const back = await read();
        await seat.page.reload();
        const again = await read();
        const ok = left.startsWith(`${Bob.name},bob,Missing`) && back === left && again === left && !url.includes("search=");
        return ok || [left, back, again, url];
    });
    await check("E31", "every colleague can be found as approver, and who misses the right is named", async () => {
        const seat = await sit("admin");
        await seat.go(`odoo/employees/${Cleo.employee}`);
        await seat.page.locator(".o_notebook .nav-link", {hasText: "Settings"}).click();
        const field = seat.page.locator("[name=pan_timesheet_approver_id] input");
        await field.fill(Bob.name);
        await seat.page.locator(".o-autocomplete--dropdown-item", {hasText: Bob.name}).first().click();
        await seat.page.click(".o_form_button_save");
        const said = await seat.dialog().innerText();
        seat.errors.length = 0; // the browser tells of the refusal
        return said.includes(`${Bob.name} needs the right`) || said;
    });
    await check("E32", "who is missing hours: a filter with the number, and the difference", async () => {
        const seat = await sit(Boss.login);
        await seat.go(`odoo/approve-timesheets?day=${s.day(-7)}`);
        const button = await text(seat, ".pan_filter_missing");
        await seat.page.click(".pan_filter_missing");
        const names = await seat.page.locator(".pan_person .pan_open").allInnerTexts();
        await shot(seat, "missing");
        return (button === `Missing (${names.length})` && names.includes(Bob.name) && !names.includes(Ann.name)) || [button, names];
    });
    await check("E33", "a salesperson sees the hours to approve on the order, with a link when they may read them", async () => {
        await s.admin.call("res.company", "write", [[s.company], {pan_invoice_approved: true}]);
        try {
            const product = await s.admin.create("product.product", {name: `Work ${RUN}`, type: "service", service_policy: "delivered_timesheet", service_tracking: "task_in_project"});
            const partner = await s.admin.create("res.partner", {name: `Customer ${RUN}`});
            const order = await s.admin.create("sale.order", {partner_id: partner, order_line: [[0, 0, {product_id: product, product_uom_qty: 20}]]});
            await s.admin.call("sale.order", "action_confirm", [[order]]);
            const [task] = await s.admin.call("project.task", "search_read", [[["sale_order_id", "=", order]], ["project_id"]]);
            await s.admin.create("account.analytic.line", {employee_id: Eve.employee, project_id: task.project_id[0], task_id: task.id, date: s.day(-7), unit_amount: 12});
            const said = [];
            for (const [login, more] of [["seller", []], ["selling", [[4, await s.admin.ref("hr_timesheet.group_hr_timesheet_approver")]]]]) {
                const seller = `${login}_${RUN}`;
                await s.admin.create("res.users", {name: seller, login: seller, password: seller, group_ids: [[4, await s.admin.ref("sales_team.group_sale_salesman_all_leads")], ...more]});
                const seat = await sit(seller);
                await seat.go(`odoo/sales/${order}`);
                const shown = seat.page.locator(".pan_to_approve, button[name=action_pan_to_approve]");
                await shown.first().waitFor();
                said.push((await shown.innerText()).replace(/\s+/g, " ").trim(), await shown.evaluate((el) => el.tagName));
                await shot(seat, `order-${login}`);
            }
            // Who invoices hears the same, and not that the product is set up wrong.
            const accountant = `invoices_${RUN}`;
            await s.admin.create("res.users", {name: accountant, login: accountant, password: accountant, group_ids: [[4, await s.admin.ref("sales_team.group_sale_salesman_all_leads")], [4, await s.admin.ref("account.group_account_invoice")]]});
            const seat = await sit(accountant);
            await seat.go(`odoo/sales/${order}`);
            await seat.page.locator("button", {hasText: "Create Invoice"}).first().click();
            await seat.dialog().getByText("Regular invoice").click();
            await seat.dialog().locator("button", {hasText: "Create Draft"}).first().click();
            const words = seat.page.getByText("There is nothing to invoice yet. Hours to approve: 12:00");
            await words.waitFor();
            await shot(seat, "order-nothing");
            seat.errors.length = 0; // the browser tells of the refusal
            return said.join() === "12 Hours To Approve,DIV,12 Hours To Approve,BUTTON" || said;
        } finally {
            await s.admin.call("res.company", "write", [[s.company], {pan_invoice_approved: false}]);
        }
    });

    // A phone

    const phone = await sit(Bob.login, {phone: true});
    await check("E21", "a phone: one day, big fields, nothing sideways", async () => {
        await phone.go("odoo/my-week");
        await phone.page.locator(".pan_day_tab").nth(1).click();
        await phone.page.locator(".pan_day_tab.active", {hasText: String(Number(s.day(1).slice(-2)))}).waitFor();
        const field = phone.page.locator(".pan_card input.pan_cell_input").first();
        const answer = saved(phone);
        await field.fill("4,5");
        await field.press("Enter");
        await answer;
        await shot(phone, "phone-week");
        const {height} = await field.boundingBox();
        const now = [await text(phone, ".pan_day_total"), await hoursOf(Bob, s.day(1)), height >= 44, await wide(phone)];
        return now.join() === "4:30,4.5,true,true" || now;
    });
    await check("E22", "a phone: the timer", async () => {
        await phone.page.click(".pan_timer_toggle");
        await shot(phone, "phone-timer");
        const ok = await wide(phone);
        await phone.dialog().locator(".pan_timer_field input").first().fill(`Website ${RUN}`);
        await phone.page.locator(".o-autocomplete--dropdown-item", {hasText: `Website ${RUN}`}).first().click();
        await phone.page.click(".pan_timer_start");
        await phone.page.waitForFunction(() => /\d/.test(document.querySelector(".pan_timer_toggle").innerText));
        const timer = await (await new Session().login(Bob.login)).call("pan.timesheet.timer", "get_timer");
        await phone.page.click(".pan_timer_toggle");
        await phone.page.click(".pan_timer_discard");
        await phone.page.click(".modal-footer .btn-primary");
        await phone.page.waitForFunction(() => !/\d/.test(document.querySelector(".pan_timer_toggle").innerText));
        return (ok && timer.project.id === s.project) || [ok, timer];
    });
    await check("E23", "a phone: approving", async () => {
        const seat = await sit(Boss.login, {phone: true});
        await seat.go(`odoo/approve-timesheets?day=${s.day(-7)}`);
        await shot(seat, "phone-approve");
        await person(seat, Bob).locator(".pan_approve").click();
        await person(seat, Bob).locator(".badge", {hasText: "Approved"}).waitFor();
        return wide(seat);
    });

    await check("E34", "a phone: what is wrong is written, and the tab of that day says so", async () => {
        await phone.page.locator(".pan_day_tab").nth(2).click();
        await phone.page.locator(".pan_day_tab.active", {hasText: String(Number(s.day(2).slice(-2)))}).waitFor();
        const field = phone.page.locator(".pan_card input.pan_cell_input").first();
        await field.fill("abc");
        await field.press("Enter");
        const why = await text(phone, ".pan_row_reason");
        await phone.page.locator(".pan_day_tab").nth(1).click();
        await phone.page.locator(".pan_day_tab.active", {hasText: String(Number(s.day(1).slice(-2)))}).waitFor();
        const marked = await phone.page.locator(".pan_day_tab").nth(2).locator(".pan_tab_unsaved").count();
        await phone.page.locator(".pan_day_tab").nth(2).click();
        await phone.page.locator(".pan_day_tab.active", {hasText: String(Number(s.day(2).slice(-2)))}).waitFor();
        await shot(phone, "phone-wrong");
        const ok = await wide(phone);
        await field.fill("");
        await field.press("Enter");
        return (why === "Type hours as 7:30 or 7.5" && marked === 1 && ok) || [why, marked, ok];
    });
    await check("E37", "a phone: Back asks before what was typed in the list of entries is lost", async () => {
        const seat = await sit(Ann.login, {phone: true});
        await seat.go("odoo/project");
        await seat.page.locator(".o_menu_toggle").first().waitFor();
        await seat.page.evaluate(() => odoo.__WOWL_DEBUG__.root.env.services.action.doAction("pan_timesheets.action_week"));
        await seat.page.locator(".pan_day_tab").nth(2).click();
        await seat.settle();
        await seat.page.locator(".pan_card", {hasText: `Design ${RUN}`}).locator(".pan_cell_more").click();
        await seat.dialog().locator(".pan_entry_value").first().fill("3:15");
        await seat.dialog().locator(".pan_entry_name").first().fill("Sketch");
        await shot(seat, "phone-entries");
        await seat.page.goBack();
        await seat.dialog().getByText("Not Saved").waitFor();
        const said = await seat.dialog().innerText();
        await shot(seat, "phone-not-saved");
        await seat.dialog().getByRole("button", {name: "Stay"}).click();
        const kept = await seat.dialog().locator(".pan_entry_value").first().inputValue();
        await seat.dialog().locator(".modal-footer .btn-primary").click();
        await seat.settle();
        const now = [said.includes("3:15 Sketch"), kept, await hoursOf(Ann, s.day(2), s.design)];
        return now.join() === "true,3:15,3.25" || [said, ...now];
    });
    await check("E38", "a phone: the week opens on the day that was chosen for the timer", async () => {
        const seat = await sit(Cleo.login, {phone: true});
        const mine = await new Session().login(Cleo.login);
        const his = await new Session().login(Boss.login);
        await his.call("pan.timesheet.week", "reopen_week", [s.day(0), Cleo.employee]);
        await mine.call("pan.timesheet.timer", "start_timer", [s.project, s.build]);
        const [{seen}] = (await his.call("pan.timesheet.week", "get_team", [s.today])).people.filter((p) => p.id === Cleo.employee);
        await his.call("pan.timesheet.week", "approve_week", [s.today, [{id: Cleo.employee, seen}]]);
        await seat.go("odoo/my-week");
        await seat.page.click(".pan_timer_toggle");
        await seat.page.click(".pan_timer_stop");
        await seat.dialog().getByText("Which day?").waitFor();
        const chosen = await seat.dialog().locator(".pan_chosen_day").innerText();
        await shot(seat, "phone-which-day");
        await seat.dialog().locator(".modal-footer .btn-primary").click();
        await seat.page.waitForURL((url) => url.search.includes(s.day(-7)));
        await seat.settle();
        const now = [chosen, await text(seat, ".pan_day_foot span"), await text(seat, ".pan_day_tab.active")];
        return (now[0].startsWith("Sunday") && now[1] === now[0] && now[2].includes(String(Number(s.day(-1).slice(-2))))) || now;
    });
    await check("E35", "a slow line: Stop waits for the description", async () => {
        const seat = await sit(Bob.login);
        const mine = await new Session().login(Bob.login);
        await mine.call("pan.timesheet.timer", "start_timer", [s.project, s.build]);
        await seat.page.route("**/update_timer", async (route) => {
            await new Promise((resolve) => setTimeout(resolve, 1500));
            await route.continue();
        });
        await seat.go("odoo/my-week");
        await seat.page.click(".pan_timer_toggle");
        await seat.page.locator("input[placeholder='Description']").fill("Slow line");
        await seat.page.click(".pan_timer_stop");
        await seat.page.waitForFunction(() => !/\d/.test(document.querySelector(".pan_timer_toggle").innerText));
        const written = await s.admin.count("account.analytic.line", [["employee_id", "=", Bob.employee], ["name", "=", "Slow line"]]);
        const notes = await seat.page.locator(".o_notification").count();
        return (written === 1 && !notes) || [written, notes];
    });

    // Around it

    await check("E24", "every screen opens", async () => {
        const seat = await sit("admin");
        for (const path of ["my-week", "approve-timesheets", "action-hr_timesheet.act_hr_timesheet_line", "action-hr_timesheet.timesheet_action_all", "action-hr_timesheet.act_hr_timesheet_report", "action-pan_timesheets.action_approval"]) {
            await seat.go(`odoo/${path}`);
            await seat.page.waitForSelector(".o_action_manager .o_control_panel");
        }
        await seat.go("odoo/settings");
        await seat.page.click(".settings_tab [data-key='hr_timesheet']");
        await seat.page.locator("[name=pan_remind_employee]").waitFor();
        await shot(seat, "settings");
    });
    await check("E25", "no error in any browser", () => {
        const errors = seats.flatMap((seat) => seat.errors).filter((e) => !/404 \(NOT FOUND\)/.test(e));
        return !errors.length || errors;
    });
    await Promise.all(seats.map((seat) => seat.close()));
    await quit();
    done();
})().catch(async (error) => {
    console.error(error);
    await quit();
    process.exit(1);
});

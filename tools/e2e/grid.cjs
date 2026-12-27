// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
// Day and month, suggestions, time left, the team, merging and several days in the calendar, in a browser. As run.cjs:
// a running Odoo with pan_timesheets, admin/admin, time in hours. SHOTS=/some/folder keeps pictures.
const {RUN, Session, check, done, open, quit} = require("./lib.cjs");
const {seed} = require("./seed.cjs");

const DAY = 24 * 3600 * 1000;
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
const fits = (seat) => seat.page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
const scale = async (seat, name) => {
    await seat.page.click(".o_view_scale_selector .scale_button_selection");
    // On a phone the choices slide in, and a click that scrolls to them meanwhile sends them away again.
    await seat.page.waitForTimeout(600);
    await seat.page.click(`.o_scale_button_${name}`);
    await seat.settle();
};

(async () => {
    const s = await seed();
    const {Ann, Bob, Boss, Cleo} = s.people;
    // The month before this one: all of its days are over.
    const [year, month] = s.today.split("-").map(Number);
    const before = (number) => new Date(Date.UTC(year, month - 2, number)).toISOString().slice(0, 10);
    const hoursOf = async (person, date) => {
        const domain = [["employee_id", "=", person.employee], ["date", "=", date]];
        const lines = await s.admin.call("account.analytic.line", "search_read", [domain, ["unit_amount"]]);
        return lines.map((line) => line.unit_amount).sort().join();
    };
    const row = (seat, name) => seat.page.locator(".pan_week_row", {hasText: `${name} ${RUN}`});
    const cell = (seat, name, column) => row(seat, name).locator(`[data-column="${column}"]`);
    const type = async (seat, field, value) => {
        const answer = seat.page.waitForResponse((r) => r.url().includes("/save_cell"));
        await field.fill(value);
        await field.press("Enter");
        await answer;
        await seat.settle(100);
    };
    await s.admin.call("project.task", "write", [[s.design], {allocated_hours: 80}]);
    await s.admin.call("project.task", "write", [[s.build], {allocated_hours: 8}]);
    const deadline = await s.admin.create("project.task", {
        name: `Launch ${RUN}`,
        project_id: s.project,
        user_ids: [[6, 0, [Ann.user, Bob.user]]],
        date_deadline: `${s.day(2)} 10:00:00`,
    });

    const ann = await sit(Ann.login);
    await check("G04", "a task with a deadline this week is suggested, below last week's lines, and leaves nothing", async () => {
        await ann.go("odoo/my-week");
        const names = await ann.page.locator(".pan_week_row").allInnerTexts();
        await shot(ann, "week-suggested");
        const said = await row(ann, "Launch").locator(".pan_row_suggested").innerText();
        const left = await s.admin.count("account.analytic.line", [["task_id", "=", deadline]]);
        return (names.length === 3 && names[2].includes("Launch") && said.startsWith("Suggested, deadline") && !left) || [names, said, left];
    });
    await check("G06", "with hours the suggestion is a line as any other, in its place", async () => {
        await type(ann, cell(ann, "Launch", 1), "2");
        const suggested = await row(ann, "Launch").locator(".pan_row_suggested").count();
        return (!suggested && (await hoursOf(Ann, s.day(1))) === "2") || suggested;
    });
    await check("G07", "what is left of the allocated time, and how much is over in red, follow the hours", async () => {
        const budget = (name) => row(ann, name).locator(".pan_row_allocated");
        const first = [await budget("Design").innerText(), await budget("Build").innerText()];
        const isRed = await budget("Build").evaluate((el) => el.classList.contains("text-danger"));
        await type(ann, cell(ann, "Design", 0), "4");
        first.push(await budget("Design").innerText());
        const ok = first.join() === "7:00 left of 80:00,2:00 over the allocated 8:00,3:00 left of 80:00" && isRed;
        return ok || [first, isRed];
    });
    await check("G01", "a month: every day, typed in as a week, and remembered in this browser", async () => {
        await scale(ann, "month");
        const days = await ann.page.locator(".pan_week_day").count();
        const last = new Date(Date.UTC(year, month, 0)).getUTCDate();
        await shot(ann, "month");
        const at = Number(s.today.slice(8)) - 1;
        await type(ann, cell(ann, "Build", at), "0:45");
        const typed = (await hoursOf(Ann, s.today)).split(",").includes("0.75");
        await ann.go("odoo/my-week");
        const title = await text(ann, ".scale_button_selection");
        await ann.page.reload();
        await ann.settle();
        const again = await ann.page.locator(".pan_week_day").count();
        return (days === last && typed && title === "Month" && again === last) || [days, typed, title, again];
    });
    await check("G02", "a day, and back to the week around it", async () => {
        await scale(ann, "day");
        const day = [await ann.page.locator(".pan_week_day").count(), await text(ann, ".pan_period")];
        await shot(ann, "day");
        await ann.page.click("button[title='Previous Day']");
        await ann.settle();
        const previous = await text(ann, ".pan_period");
        await ann.page.click("button[title='Next Day']");
        await ann.settle();
        await scale(ann, "week");
        const week = await ann.page.locator(".pan_week_day.pan_today").count();
        return (day[0] === 1 && previous !== day[1] && week === 1) || [day, previous, week];
    });
    await check("G08", "a mail opens the week of its day, also for who looks at months", async () => {
        await scale(ann, "month");
        await ann.go(`odoo/my-week?day=${s.day(-7)}`);
        const count = await ann.page.locator(".pan_week_day").count();
        await scale(ann, "week");
        return count === 7 || count;
    });

    // The team, with a month to look at

    const lines = [];
    for (let number = 1; number <= 28; number++) {
        const date = before(number);
        if (new Date(date).getUTCDay() % 6) {
            lines.push([Ann, date, 6, s.design], [Ann, date, 2, s.build], [Bob, date, number % 5 ? 8 : 5, s.design]);
        }
    }
    await s.admin.call("account.analytic.line", "create", [
        lines.map(([person, date, unit_amount, task_id]) => ({employee_id: person.employee, project_id: s.project, task_id, date, unit_amount})),
    ]);
    const boss = await sit(Boss.login);
    const group = (seat, name) => seat.page.locator(".pan_grid_group", {hasText: name});
    await check("G10", "the team: everybody I approve by day, unfolded to their tasks", async () => {
        await boss.go(`odoo/team-timesheets?day=${s.day(-7)}`);
        const names = await boss.page.locator(".pan_grid_group .pan_grid_open").allInnerTexts();
        await group(boss, Ann.name).locator(".pan_grid_toggle").click();
        await boss.page.locator(".pan_grid_child").first().waitFor();
        const children = await boss.page.locator(".pan_grid_child").allInnerTexts();
        const total = await group(boss, Ann.name).locator(".pan_grid_total").innerText();
        await shot(boss, "team-week");
        const wanted = [Ann, Bob, Cleo].map((person) => person.name).join();
        return (names.join() === wanted && children.length === 2 && total === "40:00") || [names, children, total];
    });
    await check("G13", "by project, with the people below it", async () => {
        await boss.page.click(".pan_by_project");
        const project = group(boss, `Website ${RUN}`);
        await project.locator(".pan_grid_toggle").click();
        await boss.page.locator(".pan_grid_child").first().waitFor();
        const people = await boss.page.locator(".pan_grid_child .pan_grid_open").allInnerTexts();
        await shot(boss, "team-project");
        await boss.page.click(".pan_by_employee");
        return people.join() === [Ann, Bob, Cleo].map((person) => person.name).join() || people;
    });
    await check("G14", "a month of the team, and from a name to the month of that person and back", async () => {
        await boss.page.click("button[title='Previous Week']");
        await boss.settle();
        await scale(boss, "month");
        while (!(await boss.page.url()).includes(before(1))) {
            await boss.page.click("button[title='Previous Month']");
            await boss.settle();
        }
        await shot(boss, "team-month");
        await group(boss, Bob.name).locator(".pan_grid_open").click();
        await boss.page.waitForSelector(".pan_month_table");
        const title = await text(boss, ".pan_week_employee");
        await shot(boss, "team-month-of-bob");
        await boss.page.goBack();
        await boss.page.waitForSelector(".pan_grid_month");
        const url = boss.page.url();
        return (title === Bob.name && url.includes(before(1))) || [title, url];
    });
    await check("G15", "a day opens the week of that person, to approve and correct", async () => {
        const index = lines.find(([person]) => person === Bob)[1];
        await group(boss, Bob.name).locator(".pan_grid_cell").nth(Number(index.slice(8)) - 1).click();
        await boss.page.waitForSelector(".pan_week_table");
        const days = await boss.page.locator(".pan_week_day").count();
        const isThere = await boss.page.locator(".pan_approve").count();
        return (days === 7 && isThere === 1) || [days, isThere];
    });

    // Merging

    await check("G20", "two entries of the list become one", async () => {
        await s.hours("Cleo", s.day(-1), 1, s.build, {name: "Sketch"});
        await s.hours("Cleo", s.day(-1), 2, s.design, {name: "Call"});
        const cleo = await sit(Cleo.login);
        await cleo.go("odoo/timesheets");
        await cleo.page.locator(".o_data_row", {hasText: "Sketch"}).waitFor();
        for (const name of ["Sketch", "Call"]) {
            await cleo.page.locator(".o_data_row", {hasText: name}).locator(".o_list_record_selector input").check();
        }
        await cleo.page.locator(".o_control_panel button", {hasText: "Merge"}).click();
        await cleo.dialog().locator(".modal-footer .btn-primary").waitFor();
        await shot(cleo, "merge");
        await cleo.dialog().locator(".modal-footer .btn-primary").click();
        await cleo.page.locator(".modal").waitFor({state: "detached"});
        await cleo.settle();
        const now = [await hoursOf(Cleo, s.day(-1)), await cleo.page.locator(".o_data_row", {hasText: "Sketch, Call"}).count()];
        return now.join() === "3,1" || now;
    });

    // Several days at once in the calendar

    await check("G31", "days chosen in the calendar: the open ones are written, the approved ones named", async () => {
        const his = await new Session().login(Boss.login);
        const day = lines[0][1];
        const [{seen}] = (await his.call("pan.timesheet.week", "get_team", [day])).people.filter((p) => p.id === Bob.employee);
        await his.call("pan.timesheet.week", "approve_week", [day, [{id: Bob.employee, seen}]]);
        const seat = await sit(Bob.login);
        await seat.go("odoo/timesheets");
        await seat.page.click(".o_switch_view.o_calendar");
        await seat.settle();
        await seat.page.click(".o_calendar_button_prev, .o_previous_button, button[title='Previous']");
        await seat.settle(600);
        const box = (date) => seat.page.locator(`.fc-day[data-date="${date}"]`).first().boundingBox();
        // A weekday of the approved week, and the one a week later below it.
        const later = new Date(Date.parse(day) + 7 * DAY).toISOString().slice(0, 10);
        const [from, to] = [await box(day), await box(later)];
        await seat.page.mouse.move(from.x + from.width - 8, from.y + from.height - 6);
        await seat.page.mouse.down();
        await seat.page.mouse.move(to.x + to.width - 12, to.y + to.height - 12, {steps: 8});
        await seat.page.mouse.up();
        await seat.page.locator(".o_multi_selection_buttons button", {hasText: /Add|New/}).first().click();
        const form = seat.page.locator(".o_popover .o_form_view, .o_multi_create_popover").first();
        await form.waitFor();
        await form.locator("[name=project_id] input").fill(`Website ${RUN}`);
        await seat.page.locator(".o-autocomplete--dropdown-item", {hasText: `Website ${RUN}`}).first().click();
        await form.locator("[name=unit_amount] input").fill("1:15");
        await shot(seat, "calendar-several");
        await seat.page.locator(".o_popover button", {hasText: "Add"}).last().click();
        await seat.page.locator(".o_notification", {hasText: "already approved"}).waitFor();
        await shot(seat, "calendar-approved");
        const now = [(await hoursOf(Bob, day)).includes("1.25"), (await hoursOf(Bob, later)).includes("1.25")];
        return (!now[0] && now[1]) || now;
    });

    // On a phone

    await check("G09", "a phone: a month as a calendar, one day to type in, nothing to scroll sideways", async () => {
        const seat = await sit(Ann.login, {phone: true});
        await seat.go("odoo/my-week");
        await shot(seat, "phone-week-suggested");
        await scale(seat, "month");
        await shot(seat, "phone-month");
        const isWide = await fits(seat);
        await seat.page.locator(".pan_day_tab").first().click();
        await seat.settle();
        const first = await text(seat, ".pan_day_foot span");
        await type(seat, seat.page.locator(".pan_card input.pan_cell_input").first(), "1");
        const written = (await hoursOf(Ann, `${s.today.slice(0, 8)}01`)).split(",").includes("1");
        await scale(seat, "day");
        await shot(seat, "phone-day");
        return (isWide && / 1 /.test(first) && written && (await fits(seat)) && !(await seat.page.locator(".pan_day_tab").count())) || [isWide, first, written];
    });
    await check("G16", "a phone: the team", async () => {
        const seat = await sit(Boss.login, {phone: true});
        await seat.go(`odoo/team-timesheets?day=${s.day(-7)}`);
        await group(seat, Ann.name).locator(".pan_grid_toggle").click();
        await seat.page.locator(".pan_grid_child").first().waitFor();
        await shot(seat, "phone-team");
        const isWide = await fits(seat);
        await scale(seat, "month");
        await shot(seat, "phone-team-month");
        await scale(seat, "week");
        return (isWide && (await fits(seat))) || isWide;
    });
    await check("G17", "no error in any browser", () => {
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

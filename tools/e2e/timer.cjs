// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
// The timer in a browser: Enter, the letters of My Week, on a ticket and from check in to check out. Needs a running
// Odoo with pan_timesheets_helpdesk and pan_timesheets_attendance, admin/admin, time in hours. SHOTS as in run.cjs.
const {RUN, check, done, open, quit} = require("./lib.cjs");
const {seed} = require("./seed.cjs");

const shot = async (seat, name) => {
    await seat.settle();
    process.env.SHOTS && (await seat.page.screenshot({path: `${process.env.SHOTS}/${name}.png`}));
};
const wide = (seat) => seat.page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);

(async () => {
    const s = await seed();
    const {Ann, Bob, Cleo} = s.people;
    const helpdesk = await s.admin.ref("helpdesk_mgmt.group_helpdesk_user");
    await s.admin.call("res.users", "write", [[Ann.user, Bob.user], {group_ids: [[4, helpdesk]]}]);
    const team = await s.admin.create("helpdesk.ticket.team", {name: `Support ${RUN}`, allow_timesheet: true});
    const ticket = await s.admin.create("helpdesk.ticket", {
        name: `The printer on the second floor is broken again ${RUN}`,
        description: "It is",
        team_id: team,
        project_id: s.project,
        task_id: s.design,
    });
    const linesOf = (person) =>
        s.admin.call("account.analytic.line", "search_read", [
            [["employee_id", "=", person.employee], ["date", "=", s.today]],
            ["unit_amount", "name", "task_id", "ticket_id"],
        ]);
    const at = Math.round((Date.parse(s.today) - Date.parse(s.day(0))) / 86400000);
    const toggle = (seat) => seat.page.locator(".pan_timer_toggle");
    const clock = async (seat) => (await toggle(seat).innerText()).trim();
    const description = (seat) => seat.page.locator(".pan_timer_menu input[placeholder=Description]");
    const row = (seat, name) => seat.page.locator(".pan_week_row", {hasText: `${name} ${RUN}`});
    const letter = async (seat, name) => (await row(seat, name).locator("kbd.pan_row_key").innerText()).toLowerCase();
    const today = (seat, name) => row(seat, name).locator(`[data-column="${at}"]`);

    const ann = await open(Ann.login);
    await check("K01", "the timer opens on the project of the last entries", async () => {
        await ann.go("odoo/my-week");
        await toggle(ann).click();
        await ann.settle();
        await shot(ann, "timer_start");
        const project = await ann.page.locator(".pan_timer_field input").first().inputValue();
        return project === `Website ${RUN}` || project;
    });
    await check("K02", "Enter starts, and Enter stops", async () => {
        await description(ann).fill("Call");
        await description(ann).press("Enter");
        await ann.page.waitForFunction(() => /\d:\d\d:\d\d/.test(document.querySelector(".pan_timer_toggle").innerText));
        await ann.settle(1500);
        if (!(await description(ann).isVisible())) {
            await toggle(ann).click();
        }
        await description(ann).press("Enter");
        await ann.page.waitForFunction(() => !/\d:\d\d:\d\d/.test(document.querySelector(".pan_timer_toggle").innerText));
        const lines = await linesOf(Ann);
        return lines.map((line) => line.name).join() === "Call" || lines;
    });
    await check("K03", "a letter starts and stops the timer of a line", async () => {
        await ann.go("odoo/my-week");
        const key = await letter(ann, "Design");
        await ann.page.keyboard.press(key);
        await row(ann, "Design").locator(".pan_row_timing").waitFor();
        await shot(ann, "timer_letters");
        await ann.settle(1200);
        await ann.page.keyboard.press(key);
        await row(ann, "Design").locator(".pan_row_timing").waitFor({state: "detached"});
        return true;
    });
    await check("K04", "Shift and the letter: a quarter more today, twice is a half", async () => {
        const key = (await letter(ann, "Build")).toUpperCase();
        for (const _time of [1, 2]) {
            await ann.page.keyboard.press(`Shift+${key}`);
            await ann.settle();
        }
        const value = await today(ann, "Build").inputValue();
        return value === "0:30" || value;
    });
    await check("K05", "a letter in a field is only text; after Escape twice the letters work again", async () => {
        const key = await letter(ann, "Design");
        await today(ann, "Build").click();
        await ann.page.keyboard.press(key);
        await ann.settle();
        const none = await row(ann, "Design").locator(".pan_row_timing").count();
        await ann.page.keyboard.press("Escape");
        await ann.page.keyboard.press("Escape");
        await ann.page.keyboard.press(key);
        await row(ann, "Design").locator(".pan_row_timing").waitFor();
        await ann.settle(1200);
        await ann.page.keyboard.press(key);
        await row(ann, "Design").locator(".pan_row_timing").waitFor({state: "detached"});
        return none === 0 && (await today(ann, "Build").inputValue()) === "0:30";
    });
    await check("K06", "the letters turned off stay off after a reload", async () => {
        await ann.page.locator(".pan_keys_toggle").click();
        await ann.go("odoo/my-week");
        const off = await ann.page.locator("kbd.pan_row_key").count();
        await ann.page.locator(".pan_keys_toggle").click();
        await ann.settle();
        return off === 0 && (await ann.page.locator("kbd.pan_row_key").count()) > 0;
    });

    await check("K10", "Start and Stop on a ticket, one timer there, and its name in the top bar", async () => {
        await ann.go(`odoo/action-helpdesk_mgmt.helpdesk_ticket_action/${ticket}`);
        const starts = await ann.page.locator(".o_form_view button:visible", {hasText: /start/i}).count();
        await ann.page.getByRole("button", {name: "Start Timer"}).click();
        await ann.page.getByRole("button", {name: "Stop Timer"}).waitFor();
        await ann.settle(1200);
        await shot(ann, "ticket");
        const bar = await clock(ann);
        await toggle(ann).click();
        await shot(ann, "ticket_menu");
        await ann.page.keyboard.press("Escape");
        await ann.page.getByRole("button", {name: "Stop Timer"}).first().click();
        await ann.page.getByRole("button", {name: "Start Timer"}).waitFor();
        const line = (await linesOf(Ann)).find((entry) => entry.ticket_id);
        return (starts === 1 && bar.includes("printer") && line?.task_id[0] === s.design) || [starts, bar, line];
    });
    const phone = await open(Bob.login, {phone: true});
    await check("K10p", "the same on a phone, nothing beside the screen", async () => {
        await phone.go(`odoo/action-helpdesk_mgmt.helpdesk_ticket_action/${ticket}`);
        const start = phone.page.getByRole("button", {name: "Start Timer"});
        if (!(await start.isVisible())) {
            await phone.page.locator(".o_statusbar_buttons button, .o_cp_action_menus button").first().click();
        }
        await start.click();
        await phone.settle(1200);
        await shot(phone, "ticket_phone");
        const fits = await wide(phone);
        await toggle(phone).click();
        await shot(phone, "ticket_menu_phone");
        return fits;
    });
    await check("K11", "no letters on a phone", async () => {
        await phone.go("odoo/my-week");
        await shot(phone, "timer_week_phone");
        return (await phone.page.locator("kbd.pan_row_key").count()) === 0 && (await wide(phone));
    });

    await check("K24", "check in in the top bar starts the timer, check out stops it", async () => {
        await s.admin.call("res.company", "write", [[s.company], {pan_timer_attendance: true, attendance_from_systray: true}]);
        const cleo = await open(Cleo.login);
        await cleo.go("odoo/my-week");
        const press = async () => {
            await cleo.page.locator(".o_menu_systray .fa-circle").first().click();
            await cleo.page.locator(".o-dropdown--menu button", {hasText: /check (in|out)/i}).click();
            await cleo.settle(1200);
        };
        await press();
        const running = await clock(cleo);
        await shot(cleo, "checked_in");
        await press();
        const stopped = await clock(cleo);
        await s.admin.call("res.company", "write", [[s.company], {pan_timer_attendance: false}]);
        const lines = await linesOf(Cleo);
        return (/\d:\d\d:\d\d/.test(running) && !/\d:\d\d:\d\d/.test(stopped) && lines.length === 1) || [running, stopped, lines];
    });
    await check("K37", "the setting is with the timer", async () => {
        const admin = await open("admin");
        await admin.go("odoo/settings#hr_timesheet");
        await admin.page.locator(".settings_tab .tab", {hasText: "Timesheets"}).click();
        const setting = admin.page.locator("#pan_timer_attendance");
        await setting.scrollIntoViewIfNeeded();
        await shot(admin, "timer_settings");
        return await setting.isVisible();
    });
    await check("X04", "no error in the browser", async () => {
        const errors = [...ann.errors, ...phone.errors];
        return !errors.length || errors;
    });
    await quit();
    done();
})();

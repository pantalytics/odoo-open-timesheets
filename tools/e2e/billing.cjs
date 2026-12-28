// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
// The billing rate of the month and the leaderboard, in a browser. Needs what run.cjs needs.
// SHOTS=/some/folder keeps pictures.
const {RUN, Session, check, done, open, quit} = require("./lib.cjs");
const {seed} = require("./seed.cjs");

(async () => {
    const s = await seed();
    const {Ann, Bob, Boss, Cleo} = s.people;
    const seats = [];
    const sit = async (login, options) => {
        const seat = await open(login, options);
        seats.push(seat);
        return seat;
    };
    const shot = async (seat, name) => {
        await seat.settle(500);
        if (process.env.SHOTS) {
            await seat.page.screenshot({path: `${process.env.SHOTS}/${name}.png`});
        }
    };
    const setCompany = (values) => s.admin.call("res.company", "write", [[s.company], values]);
    const text = async (seat, selector) => (await seat.page.locator(selector).first().innerText()).trim();

    const product = await s.admin.create("product.product", {
        name: `Advice ${RUN}`,
        type: "service",
        service_policy: "delivered_timesheet",
        service_tracking: "no",
    });
    const customer = await s.admin.create("res.partner", {name: `Customer ${RUN}`});
    const order = await s.admin.create("sale.order", {
        partner_id: customer,
        order_line: [[0, 0, {product_id: product}]],
    });
    await s.admin.call("sale.order", "action_confirm", [[order]]);
    const [item] = await s.admin.get("sale.order", order, "order_line");
    await s.admin.call("project.project", "write", [[s.project], {allow_billable: true, partner_id: customer}]);
    await s.admin.call("project.task", "write", [[s.design], {sale_line_id: item}]);
    await setCompany({pan_billing_rate: false});
    // Of a week over two months the screen shows one: everything here is on one day of it.
    await s.hours("Ann", s.today, 6);
    await s.hours("Bob", s.today, 7);
    await s.hours("Cleo", s.today, 3);

    const admin = await sit("admin");
    await check("B21", "off at first; Settings turns it on, and asks to set targets", async () => {
        const ann = await sit(Ann.login);
        await ann.go("odoo/my-week");
        const before = await ann.page.locator(".pan_billing").count();
        await admin.go("odoo/settings");
        await admin.page.click(".settings_tab [data-key='hr_timesheet']");
        const hidden = await admin.page.locator("[name=pan_billing_leaderboard]").count();
        await admin.page.locator("[name=pan_billing_rate] input").check();
        await admin.page.locator("[name=pan_billing_leaderboard]").waitFor();
        await admin.page.locator("[name=pan_billing_rate]").scrollIntoViewIfNeeded();
        await shot(admin, "billing-settings");
        await admin.page.click(".o_form_button_save");
        await admin.settle(1500);
        const on = await s.admin.get("res.company", s.company, "pan_billing_rate");
        return (before === 0 && hidden === 0 && on) || [before, hidden, on];
    });
    await check("B22", "the targets in one list, for two people at once", async () => {
        await admin.go("odoo/action-pan_timesheets_sale.action_billable_targets");
        await admin.page.locator(".o_searchview_input").fill(RUN);
        await admin.page.keyboard.press("Enter");
        await admin.settle();
        const rows = admin.page.locator(".o_data_row", {hasText: /Ann|Bob/});
        for (const index of [0, 1]) {
            await rows.nth(index).locator("input[type=checkbox]").first().check();
        }
        await rows.first().locator("[name=pan_billable_target_shown]").click();
        await rows.first().locator("[name=pan_billable_target_shown] input").fill("10");
        await admin.page.keyboard.press("Enter");
        await admin.dialog().locator(".btn-primary").click();
        await admin.settle();
        await shot(admin, "billing-targets");
        const found = [];
        for (const {employee} of [Ann, Bob, Cleo]) {
            found.push(await s.admin.get("hr.employee", employee, "pan_billable_target"));
        }
        return found.join() === "10,10,0" || found;
    });
    await check("B23", "the target on the employee, tab Settings", async () => {
        await admin.go(`odoo/employees/${Cleo.employee}`);
        await admin.page.locator(".nav-link[name=hr_settings]").click();
        await admin.page.locator("[name=pan_billable_target_shown] input").fill("3");
        await shot(admin, "billing-employee");
        await admin.page.click(".o_form_button_save");
        await admin.settle();
        return (await s.admin.get("hr.employee", Cleo.employee, "pan_billable_target")) === 3;
    });
    const ann = await sit(Ann.login);
    await check("B24", "My Week shows it, only of oneself, and follows what is typed", async () => {
        await ann.go("odoo/my-week");
        const read = async () => [await text(ann, ".pan_billing_billable"), await text(ann, ".pan_billing_total")];
        const [billable, total] = await read();
        const answer = ann.page.waitForResponse((r) => r.url().includes("save_cell"));
        const row = ann.page.locator(".pan_week_row", {hasText: `Build ${RUN}`});
        const column = await ann.page.locator("thead th.pan_week_day").evaluateAll((all) => all.findIndex((th) => th.classList.contains("pan_today")));
        await row.locator(`[data-column="${column}"]`).fill("1");
        await row.locator(`[data-column="${column}"]`).press("Tab");
        await answer;
        await ann.settle();
        const after = await read();
        const hour = (value) => Number(value.split(":")[0]);
        await shot(ann, "billing-week");
        const others = await ann.page.locator(".pan_billing_top").count();
        return (after[0] === billable && hour(after[1]) === hour(total) + 1 && !others) || [billable, total, after, others];
    });
    await check("B25", "without the leaderboard the server says nothing about others", async () => {
        const mine = await new Session().login(Ann.login);
        const said = await mine.call("pan.timesheet.week", "get_leaderboard", []).then(JSON.stringify, String);
        const week = JSON.stringify(await mine.call("pan.timesheet.week", "get_week", []));
        return (/no leaderboard/.test(said) && !week.includes("Bob")) || said;
    });
    await check("B26", "with it: three on top, everybody in a dialog, by rate or by all hours, and a tip", async () => {
        await setCompany({pan_billing_leaderboard: true});
        await ann.go("odoo/my-week");
        await shot(ann, "billing-week-top");
        await ann.page.click(".pan_billing_top");
        await ann.page.locator(".pan_leaderboard").waitFor();
        await shot(ann, "leaderboard");
        const tip = await text(ann, ".pan_leaderboard_tip");
        const rate = await ann.page.locator(".pan_leaderboard_person").allInnerTexts();
        await ann.page.selectOption(".pan_leaderboard_kind", "total");
        const total = await ann.page.locator(".pan_leaderboard_person").allInnerTexts();
        const has = (people, {name}) => people.some((line) => line.includes(name));
        const percents = rate.filter((line) => line.includes("%"));
        await ann.page.keyboard.press("Escape");
        return (has(rate, Bob) && has(total, Bob) && !has(rate, Boss) && percents.length === 1 && tip.length > 10) || [rate, total, tip];
    });
    await check("B27", "on a phone it fits, the leaderboard too", async () => {
        const phone = await sit(Cleo.login, {phone: true});
        await phone.go("odoo/my-week");
        await shot(phone, "phone-billing");
        const fits = () => phone.page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
        const week = await fits();
        await phone.page.click(".pan_billing_top");
        await phone.page.locator(".pan_leaderboard").waitFor();
        await shot(phone, "phone-leaderboard");
        return (week && (await fits())) || week;
    });
    await check("B28", "tips are changed under Configuration", async () => {
        await admin.go("odoo/action-pan_timesheets_sale.action_tip");
        await shot(admin, "billing-tips");
        await admin.page.getByRole("button", {name: "New"}).click();
        await admin.page.locator(".o_selected_row [name=text] input").fill(`Tip ${RUN}`);
        await admin.page.click(".o_list_button_save");
        await admin.settle();
        const made = await s.admin.call("pan.timesheet.tip", "search", [[["text", "=", `Tip ${RUN}`]]]);
        await s.admin.call("pan.timesheet.tip", "unlink", [made]);
        return made.length === 1 || made;
    });
    await check("B29", "no error in any browser", () => {
        const errors = seats.flatMap((seat) => seat.errors).filter((e) => !/404 \(NOT FOUND\)/.test(e));
        return !errors.length || errors;
    });
    await setCompany({pan_billing_rate: false});
    await quit();
    done();
})().catch(async (error) => {
    console.error(error);
    await quit();
    process.exit(1);
});

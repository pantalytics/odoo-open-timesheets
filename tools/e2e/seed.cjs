// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
// The people and hours the checks work with, new on every run: a company of their own would hide the menus.
const {RUN, Session} = require("./lib.cjs");

const GROUPS = {
    user: "hr_timesheet.group_hr_timesheet_user",
    approver: "hr_timesheet.group_hr_timesheet_approver",
    manager: "hr_timesheet.group_timesheet_manager",
};
const DAY = 24 * 3600 * 1000;

// The Monday of this week and the days after it, by the clock of the people here.
const today = new Date().toLocaleDateString("sv", {timeZone: "Europe/Amsterdam"});
const monday = Date.parse(today) - ((new Date(today).getUTCDay() + 6) % 7) * DAY;
const day = (number) => new Date(monday + number * DAY).toISOString().slice(0, 10);

async function seed() {
    const admin = await new Session().login("admin");
    const lang = await admin.ref("base.lang_en");
    await admin.call("res.lang", "write", [[lang], {week_start: "1"}]);
    const company = await admin.ref("base.main_company");
    const people = {};
    for (const [name, group, manager] of [
        ["Boss", "approver"],
        ["Ann", "user", "Boss"],
        ["Bob", "user", "Boss"],
        ["Cleo", "user", "Boss"],
        ["Eve", "approver"],
        ["Max", "manager"],
    ]) {
        const login = `${name.toLowerCase()}_${RUN}`;
        const user = await admin.create("res.users", {
            name: `${name} ${RUN}`,
            login,
            password: login,
            email: `${login}@example.com`,
            tz: "Europe/Amsterdam",
            group_ids: [[4, await admin.ref(GROUPS[group])], [4, await admin.ref("project.group_project_user")]],
        });
        const employee = await admin.create("hr.employee", {
            name: `${name} ${RUN}`,
            user_id: user,
            company_id: company,
            tz: "Europe/Amsterdam",
            date_version: "2020-01-01",
            contract_date_start: "2020-01-01",
            parent_id: manager ? people[manager].employee : false,
        });
        people[name] = {login, user, employee, name: `${name} ${RUN}`};
    }
    const project = await admin.create("project.project", {
        name: `Website ${RUN}`,
        privacy_visibility: "employees",
        company_id: company,
    });
    const [design, build] = await admin.call("project.task", "create", [
        [
            {name: `Design ${RUN}`, project_id: project},
            {name: `Build ${RUN}`, project_id: project},
        ],
    ]);
    const hours = (name, date, unit_amount, task = design, values = {}) =>
        admin.create("account.analytic.line", {
            employee_id: people[name].employee,
            project_id: project,
            task_id: task,
            date,
            unit_amount,
            ...values,
        });
    for (const number of [-7, -6, -5, -4, -3]) {
        await hours("Ann", day(number), 6);
        await hours("Ann", day(number), 2, build);
        await hours("Bob", day(number), 7);
    }
    await hours("Cleo", day(-7), 8);
    return {admin, people, project, design, build, hours, day, today, company};
}

module.exports = {seed};

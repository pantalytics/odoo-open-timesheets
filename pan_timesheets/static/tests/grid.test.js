// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { beforeEach, expect, test } from "@odoo/hoot";
import { click, queryAllTexts } from "@odoo/hoot-dom";
import { advanceTime, animationFrame, delay, mockDate } from "@odoo/hoot-mock";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import {
    contains,
    getService,
    mountWithCleanup,
    onRpc,
    patchWithCleanup,
} from "@web/../tests/web_test_helpers";
import { browser } from "@web/core/browser/browser";
import { session } from "@web/session";
import { WebClient } from "@web/webclient/webclient";
import {
    groupByEmployee,
    groupByProject,
} from "@pan_timesheets/team_grid/team_grid";

const { DateTime } = luxon;

defineMailModels();

const HOURS = { name: "hours", factor: 1 };
const WEBSITE = { id: 1, name: "Website" };
const DESIGN = { id: 11, name: "Design" };
const pad = (number) => String(number).padStart(2, "0");
const range = (first, last) =>
    Array.from({ length: last - first + 1 }, (_, index) => `2030-01-${pad(first + index)}`);

// What the server was asked, and what it adds to the lines.
let asked, rows;

function getWeek(day, scale) {
    const days = { day: [day || "2030-01-09"], week: range(7, 13), month: range(1, 31) }[scale];
    return {
        scale,
        first: days[0],
        last: days.at(-1),
        offset: scale === "month" ? 1 : 0,
        today: "2030-01-09",
        previous: "2029-12-01",
        next: "2030-02-01",
        employee: { id: 5, name: "Ann" },
        is_own: true,
        most: 24,
        unit: "hours",
        days: days.map((date) => ({ date, expected: 8, closed: false })),
        rows: rows.map((row) => ({ project: WEBSITE, task: DESIGN, cells: {}, locked: false, ...row })),
        empty: "empty",
        can_approve: true,
        can_reopen: true,
        state: "open",
        approvals: [],
        waiting: true,
        seen: "",
    };
}

const person = (id, name, cells, values = {}) => ({
    id,
    name,
    unit: HOURS,
    rows: [{ project: WEBSITE, task: DESIGN, cells }],
    expected: Object.fromEntries(range(7, 11).map((day) => [day, 8])),
    closed: [],
    state: "open",
    ...values,
});

const PEOPLE = [
    person(5, "Ann", { "2030-01-07": 8, "2030-01-08": 3 }),
    person(6, "Bob", { "2030-01-07": 4 }, { closed: ["2030-01-07"], expected: null }),
];

beforeEach(() => {
    mockDate("2030-01-09 10:00:00");
    [asked, rows] = [[], [{}]];
    patchWithCleanup(session, { pan_timer: false });
    onRpc("pan.timesheet.week", "get_week", ({ args }) => {
        asked.push(args.slice(1));
        return getWeek(args[1], args[2]);
    });
    onRpc("pan.timesheet.week", "save_cell", ({ args }) => {
        asked.push(args.at(-1));
        rows = [{ cells: { [args[3]]: { value: args[5][0].value, seen: "x", lines: [] } } }];
        rows.push({ task: { id: 13, name: "New" }, suggested: { reason: "recent", date: false } });
        return { changed: false, week: getWeek(args[3], args.at(-1)) };
    });
    onRpc("pan.timesheet.week", "get_team_grid", ({ args }) => {
        asked.push(args);
        const days = args[1] === "month" ? range(1, 31) : range(7, 13);
        return {
            scale: args[1],
            first: days[0],
            last: days.at(-1),
            today: "2030-01-09",
            previous: "2029-12-31",
            next: "2030-01-14",
            days,
            people: PEOPLE,
        };
    });
});

async function open(tag = "week", context = {}) {
    await mountWithCleanup(WebClient);
    await getService("action").doAction(
        { type: "ir.actions.client", tag: `pan_timesheets.${tag}` },
        { additionalContext: context }
    );
    await animationFrame();
}

async function choose(scale) {
    await contains(".scale_button_selection").click();
    await contains(`.o_scale_button_${scale}`).click();
    await animationFrame();
}

test.tags("desktop");
test("day, week and month, and the last one is remembered", async () => {
    await open();
    expect(".pan_week_day").toHaveCount(7);
    expect(".pan_approve").toHaveCount(1);
    await choose("month");
    expect(".pan_week_day").toHaveCount(31);
    expect(".pan_period").toHaveText("January 2030");
    // About a week: not here.
    expect(".pan_approve").toHaveCount(0);
    expect(".pan_copy").toHaveCount(0);
    expect("button[title='Next Month']").toHaveCount(1);
    expect(browser.localStorage.getItem("pan_timesheets.week.scale")).toBe("month");
    await choose("day");
    expect(asked).toEqual([
        [false, "week"],
        ["2030-01-09", "month"],
        ["2030-01-09", "day"],
    ]);
    expect(".pan_period").toHaveText("Wednesday 9 January 2030");
});

test.tags("desktop");
test("the menu opens the last scale, a week from elsewhere is a week", async () => {
    browser.localStorage.setItem("pan_timesheets.week.scale", "month");
    await open();
    expect(".pan_week_day").toHaveCount(31);
    await getService("action").doAction(
        { type: "ir.actions.client", tag: "pan_timesheets.week" },
        { additionalContext: { pan_week: "2030-01-07" } }
    );
    await animationFrame();
    expect(".pan_week_day").toHaveCount(7);
});

test.tags("desktop");
test("typing in a month is answered with the month, and suggests nothing more", async () => {
    browser.localStorage.setItem("pan_timesheets.week.scale", "month");
    rows = [{ suggested: { reason: "deadline", date: "2030-01-09" } }];
    await open();
    expect(".pan_row_suggested").toHaveText("Suggested, deadline 9 January");
    await contains('[data-row="0"][data-column="30"]').edit("2", { confirm: "blur" });
    await animationFrame();
    expect(asked.at(-1)).toBe("month");
    expect(".pan_week_day").toHaveCount(31);
    expect(".pan_week_row").toHaveCount(1);
    expect(".pan_row_suggested").toHaveCount(0);
    expect(".pan_grand_total").toHaveText("2:00");
});

test.tags("desktop");
test("asks before another scale loses what is not saved", async () => {
    await open();
    await contains('[data-row="0"][data-column="0"]').edit("abc", { confirm: "blur" });
    await choose("month");
    expect(".modal").toHaveCount(1);
    await contains(".modal .btn-secondary").click();
    await animationFrame();
    expect(".pan_week_day").toHaveCount(7);
    expect(browser.localStorage.getItem("pan_timesheets.week.scale")).toBe(null);
});

test.tags("desktop");
test("what is left of the allocated time, and over in colour", async () => {
    rows = [
        { allocated: { value: 8, spent: 2.5 } },
        { task: { id: 12, name: "Build" }, allocated: { value: 8, spent: 9.25 } },
        { task: { id: 13, name: "Exactly" }, allocated: { value: 0.1 + 0.2, spent: 0.3 } },
        { task: { id: 14, name: "None" }, allocated: false },
    ];
    await open();
    expect(queryAllTexts(".pan_row_allocated")).toEqual([
        "5:30 left of 8:00",
        "1:15 over the allocated 8:00",
        "0:00 left of 0:18",
    ]);
    expect(".pan_row_allocated.text-danger").toHaveCount(1);
});

test.tags("mobile");
test("a month on a phone: its days as a calendar, one to type in", async () => {
    await open();
    await choose("month");
    expect(".pan_month_tabs .pan_day_tab").toHaveCount(31);
    // The first of January is a Tuesday.
    expect(".pan_month_tabs > span").toHaveCount(1);
    expect(queryAllTexts(".pan_month_names span")).toEqual(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]);
    expect(".pan_day_tab.active").toHaveText(/^9/);
    expect(".pan_card").toHaveCount(1);
    const { clientWidth, scrollWidth } = document.documentElement;
    expect(scrollWidth).toBe(clientWidth);
    await choose("day");
    expect(".pan_day_tab").toHaveCount(0);
    expect(".pan_card").toHaveCount(1);
});

test("the hours of the team, by employee and by project", async () => {
    const [ann] = groupByEmployee(PEOPLE);
    expect(ann.cells).toEqual({ "2030-01-07": 8, "2030-01-08": 3 });
    const [website, ...others] = groupByProject(PEOPLE, HOURS);
    expect(others).toHaveLength(0);
    expect(website.cells).toEqual({ "2030-01-07": 12, "2030-01-08": 3 });
    expect(website.children.map(({ name, cells }) => [name, cells["2030-01-07"]])).toEqual([
        ["Ann", 8],
        ["Bob", 4],
    ]);
    // Nothing was added to what the server sent.
    expect(PEOPLE[0].rows[0].cells).toEqual({ "2030-01-07": 8, "2030-01-08": 3 });
});

test.tags("desktop");
test("the team: totals, what is short, unfolded and by project", async () => {
    await open("team_grid");
    expect(queryAllTexts(".pan_grid_total")).toEqual(["11:00", "4:00"]);
    expect(".pan_grid_grand").toHaveText("15:00");
    // Tuesday and Wednesday, not the days to come, and nobody without a contract.
    expect(queryAllTexts("td.text-danger")).toEqual(["3:00", "0:00"]);
    await contains(".pan_grid_toggle:eq(0)").click();
    expect(".pan_grid_child").toHaveCount(1);
    expect(".pan_grid_child th").toHaveText("Website / Design");
    await contains(".pan_by_project").click();
    expect(".pan_grid_group").toHaveCount(1);
    expect(".pan_grid_group .pan_grid_total").toHaveText("15:00");
    await contains(".pan_by_employee").click();
    await contains(".pan_grid_search").edit("bo");
    expect(queryAllTexts(".pan_grid_group .pan_grid_open")).toEqual(["Bob"]);
    expect(".pan_grid_grand").toHaveText("4:00");
    await choose("month");
    expect(asked.at(-1)).toEqual(["2030-01-09", "month"]);
    expect(".pan_grid_day").toHaveCount(31);
});

test.tags("desktop");
test("the team: a day opens the week of the person", async () => {
    await open("team_grid");
    patchWithCleanup(getService("action"), {
        doAction: (action, options) => {
            expect.step([action, options.additionalContext]);
        },
    });
    await contains(".pan_grid_group:eq(1) .pan_grid_cell:eq(1)").click();
    await contains(".pan_grid_open:eq(0)").click();
    expect.verifySteps([
        ["pan_timesheets.action_week", { active_id: 6, pan_day: "2030-01-08" }],
        ["pan_timesheets.action_week", { active_id: 5, pan_week: "2030-01-07", pan_scale: "week" }],
    ]);
});

for (const tag of ["week", "team", "team_grid"]) {
    test.tags("desktop");
    test(`Next and Previous right after each other go back to the same week: ${tag}`, async () => {
        const seen = [];
        let isSlow = false;
        const answer = (values) => async ({ args, method }) => {
            const day = method === "get_week" ? args[1] : args[0];
            const first = DateTime.fromISO(day || "2030-01-07").startOf("week");
            const on = (days) => first.plus({ days }).toISODate();
            seen.push(on(0));
            if (isSlow) {
                await delay(50);
            }
            return { ...values(args), first: on(0), last: on(6), previous: on(-7), next: on(7) };
        };
        const team = { today: "2030-01-09", people: [], can_open_employee: false };
        const grid = { scale: "week", today: "2030-01-09", days: range(7, 13), people: [] };
        onRpc("pan.timesheet.week", "get_week", answer((args) => getWeek(args[1], args[2])));
        onRpc("pan.timesheet.week", "get_team", answer(() => team));
        onRpc("pan.timesheet.week", "get_team_grid", answer(() => grid));
        await open(tag);
        seen.length = 0;
        isSlow = true;
        await click("button[title='Next Week']");
        await click("button[title='Next Week']");
        await click("button[title='Previous Week']");
        for (let step = 0; step < 4; step++) {
            await advanceTime(60);
            await animationFrame();
        }
        expect(seen).toEqual(["2030-01-14", "2030-01-21", "2030-01-14"]);
    });
}

test.tags("desktop");
test("a cell set back to what it was, and changed again", async () => {
    const known = [];
    onRpc("pan.timesheet.week", "save_cell", ({ args }) => {
        const [, , , date, seen, [line], scale] = args;
        known.push(seen);
        const value = line?.value || 0;
        rows = [{ cells: value ? { [date]: { value, seen: `seen ${value}`, lines: [] } } : {} }];
        return { changed: false, week: getWeek(date, scale) };
    });
    await open();
    for (const text of ["8", "", "7", "", "8"]) {
        await contains('[data-row="0"][data-column="0"]').edit(text, { confirm: "blur" });
        await animationFrame();
    }
    expect(known).toEqual(["empty", "seen 8", "empty", "seen 7", "empty"]);
});

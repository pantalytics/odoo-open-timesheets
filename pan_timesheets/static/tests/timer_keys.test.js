// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { beforeEach, expect, test } from "@odoo/hoot";
import { press, queryAllTexts } from "@odoo/hoot-dom";
import { advanceTime, animationFrame, mockDate } from "@odoo/hoot-mock";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import {
    contains,
    defineModels,
    fields,
    getService,
    models,
    mountView,
    mountWithCleanup,
    onRpc,
    patchWithCleanup,
} from "@web/../tests/web_test_helpers";
import { browser } from "@web/core/browser/browser";
import { session } from "@web/session";
import { WebClient } from "@web/webclient/webclient";
import { addStep } from "@pan_timesheets/week/week_keys";

defineMailModels();

class Project extends models.Model {
    _name = "project.project";
    name = fields.Char();
    _records = [{ id: 1, name: "Website" }, { id: 2, name: "Shop" }];
}
class Task extends models.Model {
    _name = "project.task";
    name = fields.Char();
    _records = [{ id: 11, name: "Design" }];
}
class Ticket extends models.Model {
    _name = "x.ticket";
    name = fields.Char();
    _records = [{ id: 7, name: "Printer" }, { id: 8, name: "Screen" }];
}
defineModels([Project, Task, Ticket]);

const TODAY = "2030-01-09";
const DAYS = ["07", "08", "09", "10", "11", "12", "13"].map((day) => `2030-01-${day}`);
const PROJECT = { id: 1, name: "Website" };
const TASKS = [{ id: 12, name: "Build" }, { id: 11, name: "Design" }];
const TIMER = { id: 7, project: PROJECT, task: TASKS[1], source: false, name: "", seconds: 0, paused: false, day: TODAY };

let lines, extra, running, defaultProject;

function getWeek() {
    const rows = TASKS.map((task) => {
        const own = lines.filter((line) => line.task === task.id);
        const cell = {
            value: own.reduce((total, line) => total + line.value, 0),
            seen: JSON.stringify(own),
            lines: own.map((line) => ({ locked: false, reason: "", state: "open", ...line })),
        };
        return { project: PROJECT, task, cells: own.length ? { [TODAY]: cell } : {}, locked: false };
    });
    return {
        first: DAYS[0], last: DAYS[6], today: TODAY, previous: "2029-12-31", next: "2030-01-14",
        employee: { id: 5, name: "Ann" }, is_own: true, most: 24, unit: "hours", step: 0.25,
        days: DAYS.map((date) => ({ date, expected: 8, closed: false })),
        rows, empty: "empty", can_approve: false, can_reopen: false, state: "open", approvals: [],
        waiting: false, seen: "", ...extra,
    };
}

beforeEach(() => {
    mockDate("2030-01-09 10:00:00");
    [lines, extra, running, defaultProject] = [[], {}, false, false];
    patchWithCleanup(session, { pan_timer: false });
    onRpc("pan.timesheet.week", "get_week", () => getWeek());
    onRpc("pan.timesheet.week", "save_cell", ({ args }) => {
        const [, , task, , , sent] = args;
        expect.step(`save ${task} ${sent.map((line) => `${line.id}=${line.value}`)}`);
        lines = lines.filter((line) => line.task !== task);
        lines.push(...sent.map((line, index) => ({ ...line, task, id: line.id || 50 + index })));
        return { changed: false, week: getWeek() };
    });
    onRpc("pan.timesheet.timer", "get_timer", () => running);
    onRpc("pan.timesheet.timer", "get_default_project", () => defaultProject);
    onRpc("pan.timesheet.timer", "start_timer", ({ args }) => {
        expect.step(`start ${args.map((arg) => (arg && arg.model ? `${arg.model},${arg.id}` : arg))}`);
        const source = args[4] && { ...args[4], name: "Printer" };
        running = { ...TIMER, task: TASKS.find(({ id }) => id === args[1]) || false, source: source || false, name: args[2] || "" };
        return { timer: running, changed: false, ask: false };
    });
    onRpc("pan.timesheet.timer", "update_timer", () => ({ timer: running, changed: false, ask: false }));
    onRpc("pan.timesheet.timer", "stop_timer", ({ args }) => {
        expect.step(`stop ${args}`);
        running = false;
        return { timer: false, changed: false, ask: false };
    });
});

async function open() {
    await mountWithCleanup(WebClient);
    await getService("action").doAction({ type: "ir.actions.client", tag: "pan_timesheets.week" });
    await animationFrame();
}

async function key(keys) {
    await press(keys);
    await animationFrame();
    await animationFrame();
}

test("a step goes on the entry without a description, on the only one, or on a new one", () => {
    const line = (id, value, name, locked = false) => ({ id, value, name, locked });
    const values = (cell) => addStep(cell, 0.25).map(({ id, value }) => `${id}=${value}`);
    expect(values(undefined)).toEqual(["false=0.25"]);
    expect(values({ lines: [line(1, 1, "Call")] })).toEqual(["1=1.25"]);
    expect(values({ lines: [line(1, 1, "Call"), line(2, 2, "")] })).toEqual(["1=1", "2=2.25"]);
    expect(values({ lines: [line(1, 1, "Call"), line(2, 2, "Mail")] })).toEqual(["1=1", "2=2", "false=0.25"]);
    // What is locked is not sent, and a new entry stands next to it.
    expect(values({ lines: [line(1, 1, "", true), line(2, 2, "Mail")] })).toEqual(["2=2", "false=0.25"]);
});

test.tags("desktop");
test("the letter of a line starts and stops the timer there", async () => {
    await open();
    expect(queryAllTexts("kbd.pan_row_key")).toEqual(["A", "B"]);
    expect(".pan_week_row:eq(1) .pan_row_timer").toHaveAttribute("aria-keyshortcuts", "B");
    await key("b");
    expect.verifySteps(["start 1,11,false,false"]);
    expect(".pan_week_row:eq(1) .pan_row_timing").toHaveCount(1);
    await advanceTime(1000);
    await key("b");
    expect.verifySteps(["stop 7"]);
    await key("c");
    expect.verifySteps([]);
});

test.tags("desktop");
test("with Shift it adds a step to today", async () => {
    await open();
    await key(["shift", "a"]);
    expect.verifySteps(["save 12 false=0.25"]);
    await key(["shift", "a"]);
    expect.verifySteps(["save 12 50=0.5"]);
    expect('[data-row="0"][data-column="2"]').toHaveValue("0:30");
    lines = [{ id: 1, task: 12, value: 23.9, name: "" }];
    await contains("button[title='Next Week']").click();
    await animationFrame();
    await key(["shift", "a"]);
    expect.verifySteps([]);
    expect(".o_notification").toHaveCount(1);
});

test.tags("desktop");
test("not while somebody types", async () => {
    await open();
    await contains('[data-row="0"][data-column="2"]').click();
    await key("a");
    await key(["shift", "a"]);
    expect.verifySteps([]);
    // The first Escape takes back what was typed, the second leaves the field.
    await key("Escape");
    await key("Escape");
    expect(document.activeElement).toBe(document.body);
    expect.verifySteps([]);
    await key("a");
    expect.verifySteps(["start 1,12,false,false"]);
});

test.tags("desktop");
test("not in another week, on a closed day or for somebody else", async () => {
    extra = { days: DAYS.map((date) => ({ date, expected: 8, closed: date === TODAY })) };
    await open();
    expect("kbd.pan_row_key").toHaveCount(0);
    await key("a");
    expect.verifySteps([]);
});

test.tags("desktop");
test("the letters go off, and stay off", async () => {
    await open();
    expect(".pan_keys_toggle").toHaveAttribute("aria-pressed", "true");
    await contains(".pan_keys_toggle").click();
    expect("kbd.pan_row_key").toHaveCount(0);
    expect(".pan_keys_toggle").toHaveAttribute("aria-pressed", "false");
    expect(browser.localStorage.getItem("pan_timesheets.letters_off")).toBe("1");
    await key("a");
    expect.verifySteps([]);
    await contains(".pan_keys_toggle").click();
    expect("kbd.pan_row_key").toHaveCount(2);
});

test.tags("mobile");
test("no letters on a phone", async () => {
    await open();
    expect("kbd.pan_row_key").toHaveCount(0);
});

test.tags("desktop");
test("Enter starts on the project of the last entries, and stops", async () => {
    defaultProject = { id: 2, name: "Shop" };
    await mountWithCleanup(WebClient);
    await contains(".pan_timer_toggle").click();
    await animationFrame();
    expect(".pan_timer_field:eq(0) input").toHaveValue("Shop");
    expect(".pan_timer_menu input[placeholder=Description]").toBeFocused();
    await contains(".pan_timer_menu input[placeholder=Description]").edit("Call", { confirm: false });
    await key("Enter");
    expect.verifySteps(["start 2,false,Call,false"]);
    await animationFrame();
    if (!document.querySelector(".pan_timer_menu")) {
        await contains(".pan_timer_toggle").click();
    }
    await contains(".pan_timer_menu input[placeholder=Description]").click();
    await advanceTime(1000);
    await key("Enter");
    expect.verifySteps(["stop 7"]);
});

test.tags("desktop");
test("a timer on a ticket has its name, and no project to choose", async () => {
    running = { ...TIMER, source: { model: "x.ticket", id: 7, name: "Printer" }, seconds: 60, paused: true };
    patchWithCleanup(session, { pan_timer: running });
    let clock = 5000;
    patchWithCleanup(browser, { performance: { now: () => clock } });
    await mountWithCleanup(WebClient);
    clock += 30000;
    await advanceTime(1000);
    await contains(".pan_timer_toggle").click();
    // Ended by something else: it stands still.
    expect(".pan_timer_toggle").toHaveText(/0:01:00/);
    expect(".pan_timer_source").toHaveText("Printer");
    expect(".pan_timer_field").toHaveCount(0);
});

for (const preset of ["desktop", "mobile"]) {
    test.tags(preset);
    test(`Start and Stop on the form of a ticket, ${preset}`, async () => {
        await mountView({
            type: "form",
            resModel: "x.ticket",
            resId: 7,
            arch: `<form><header><widget name="pan_source_timer"/></header><field name="name"/></form>`,
        });
        await contains(".o_form_statusbar button:contains(Timer)").click();
        await animationFrame();
        expect.verifySteps(["start false,false,false,false,x.ticket,7"]);
        await advanceTime(1000);
        await contains(".o_form_statusbar button:contains(Timer)").click();
        await animationFrame();
        expect.verifySteps(["stop 7"]);
    });
}

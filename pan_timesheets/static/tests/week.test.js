// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { beforeEach, expect, test } from "@odoo/hoot";
import { press, queryAllTexts, queryAllValues, queryOne } from "@odoo/hoot-dom";
import { advanceTime, animationFrame, Deferred, mockDate } from "@odoo/hoot-mock";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import {
    contains,
    getMockEnv,
    getService,
    mountWithCleanup,
    onRpc,
    patchWithCleanup,
} from "@web/../tests/web_test_helpers";
import { browser } from "@web/core/browser/browser";
import { ConnectionLostError } from "@web/core/network/rpc";
import { session } from "@web/session";
import { WebClient } from "@web/webclient/webclient";

defineMailModels();

const DAYS = ["07", "08", "09", "10", "11", "12", "13"].map((day) => `2030-01-${day}`);
const PROJECT = { id: 1, name: "Website" };
const DESIGN = { id: 11, name: "Design" };
const BUILD = { id: 12, name: "Build" };

// The server's side: the entries, and the week as it makes it from them.
let entries, saves, wait, closed, nextId, onlyUsed, locked;

function seen(lines) {
    return lines.length ? JSON.stringify(lines.map((l) => [l.id, l.value, l.name])) : "empty";
}

function getWeek() {
    const rows = [BUILD, DESIGN].map((task) => {
        const cells = {};
        for (const date of DAYS) {
            const lines = entries.filter((line) => line.task === task.id && line.date === date);
            if (lines.length) {
                const value = lines.reduce((total, line) => total + line.value, 0);
                cells[date] = {
                    value,
                    seen: seen(lines),
                    lines: lines.map((line) => ({ locked: false, state: "open", ...line })),
                };
            }
        }
        return { project: PROJECT, task, cells, locked: locked.includes(task.id) };
    }).filter((row) => !onlyUsed || Object.keys(row.cells).length);
    return {
        first: DAYS[0],
        last: DAYS[6],
        today: "2030-01-09",
        previous: "2029-12-31",
        next: "2030-01-14",
        employee: { id: 5, name: "Ann" },
        is_own: true,
        unit: "hours",
        days: DAYS.map((date, index) => ({ date, expected: index < 5 ? 8 : 0, closed: closed.includes(date) })),
        rows,
        empty: "empty",
        can_approve: false,
        can_reopen: false,
        state: closed.length ? "partly" : "open",
        approvals: closed.length ? [{ name: "Boss", on: "2030-01-08 10:00:00" }] : [],
        waiting: false,
        seen: "",
    };
}

beforeEach(() => {
    mockDate("2030-01-09 10:00:00");
    entries = [
        { id: 1, task: 11, date: DAYS[0], value: 8, name: "" },
        { id: 2, task: 12, date: DAYS[1], value: 2, name: "Sketch" },
        { id: 3, task: 12, date: DAYS[1], value: 1, name: "" },
    ];
    [saves, wait, closed, nextId, onlyUsed, locked] = [[], null, [], 10, false, []];
    patchWithCleanup(session, { pan_timer: false });
    onRpc("pan.timesheet.week", "get_week", () => getWeek());
    onRpc("pan.timesheet.week", "save_cell", async ({ args }) => {
        const [, , task, date, was, lines] = args;
        saves.push([date, lines.map((line) => line.value).join()].join(" "));
        await wait;
        const here = entries.filter((line) => line.task === task && line.date === date);
        const changed = seen(here) !== was;
        if (!changed) {
            entries = entries.filter((line) => !here.includes(line));
            for (const { id, value, name } of lines) {
                if (value) {
                    entries.push({ id: id || nextId++, task, date, value, name });
                }
            }
        }
        return { changed, week: getWeek() };
    });
});

async function open(prepare = () => {}) {
    await mountWithCleanup(WebClient);
    prepare();
    await getService("action").doAction({ type: "ir.actions.client", tag: "pan_timesheets.week" });
    await animationFrame();
}

const field = (row, column) => `[data-row="${row}"][data-column="${column}"]`;
const type = (row, column, text) => contains(field(row, column)).edit(text, { confirm: "blur" });

test.tags("desktop");
test("the week with its totals and the contract", async () => {
    await open();
    expect(queryAllTexts(".pan_week_row .pan_week_total")).toEqual(["3:00", "8:00"]);
    expect(queryAllTexts("td.pan_day_total")).toEqual(["8:00", "3:00", "0:00", "0:00", "0:00", "0:00", "0:00"]);
    expect(".pan_grand_total").toHaveText("11:00");
    expect(".pan_contract").toHaveText("40:00");
    expect(".pan_difference").toHaveText("-29:00");
});

test.tags("desktop");
test("typing saves once, also when nothing changed in between", async () => {
    await open();
    await type(1, 2, "7:30");
    await animationFrame();
    expect(saves).toEqual(["2030-01-09 7.5"]);
    expect(".pan_grand_total").toHaveText("18:30");
    await contains(field(1, 2)).click();
    await press("Enter");
    await animationFrame();
    expect(saves).toHaveLength(1);
});

test.tags("desktop");
test("what is no number is not saved and stays", async () => {
    await open();
    await type(1, 2, "abc");
    await animationFrame();
    expect(saves).toEqual([]);
    expect(field(1, 2)).toHaveClass("pan_cell_wrong");
    expect(field(1, 2)).toHaveValue("abc");
    await contains(field(1, 2)).click();
    await press("Escape");
    await animationFrame();
    expect(field(1, 2)).toHaveValue("");
    expect(field(1, 2)).not.toHaveClass("pan_cell_wrong");
});

test.tags("desktop");
test("the keyboard goes through the week and past a list of entries", async () => {
    await open();
    await contains(field(1, 0)).click();
    await press("ArrowRight");
    expect(field(1, 1)).toBeFocused();
    await press("ArrowUp");
    expect(field(0, 1)).toBeFocused();
    expect(field(0, 1)).toHaveClass("pan_cell_button");
    await press("ArrowLeft");
    expect(field(0, 0)).toBeFocused();
    await press("Enter");
    expect(field(1, 0)).toBeFocused();
    await press("Enter");
    expect(field(1, 0)).toBeFocused({ message: "There is nothing below" });
});

test.tags("desktop");
test("the same cell twice while the first save is under way", async () => {
    await open();
    wait = new Deferred();
    await type(1, 2, "3");
    await type(1, 2, "4");
    await type(1, 3, "5");
    expect(saves).toHaveLength(1);
    wait.resolve();
    await animationFrame();
    await animationFrame();
    await animationFrame();
    expect(saves).toEqual(["2030-01-09 3", "2030-01-09 4", "2030-01-10 5"]);
    expect(entries.filter((line) => line.date === DAYS[2])).toHaveLength(1);
    expect(field(1, 2)).toHaveValue("4:00");
    expect(".o_notification").toHaveCount(0);
});

test.tags("desktop");
test("what is being typed is not lost by an answer about another cell", async () => {
    await open();
    wait = new Deferred();
    await type(1, 2, "3");
    await contains(field(1, 3)).click();
    queryOne(field(1, 3)).value = "6";
    queryOne(field(1, 3)).dispatchEvent(new Event("input", { bubbles: true }));
    wait.resolve();
    await animationFrame();
    await animationFrame();
    expect(field(1, 3)).toHaveValue("6");
});

test.tags("desktop");
test("somebody else was first", async () => {
    await open();
    entries[0].value = 4;
    await type(1, 0, "7");
    await animationFrame();
    expect(field(1, 0)).toHaveValue("4:00");
    expect(".o_notification").toHaveCount(1);
    expect(entries[0].value).toBe(4);
});

/** save_cell gets no answer until this is called. */
async function openWithoutConnection() {
    let isLost = true;
    await open(() =>
        patchWithCleanup(getService("orm"), {
            call(model, method) {
                return isLost && method === "save_cell"
                    ? Promise.reject(new ConnectionLostError("/"))
                    : super.call(...arguments);
            },
        })
    );
    return () => (isLost = false);
}

test.tags("desktop");
test("without a connection the hours stay, and Enter sends them again", async () => {
    expect.errors(1);
    const connect = await openWithoutConnection();
    await type(1, 2, "6");
    await animationFrame();
    expect(field(1, 2)).toHaveValue("6");
    expect(field(1, 2)).toHaveClass("pan_cell_wrong");
    expect(field(1, 2)).toHaveAttribute("title", "Not Saved");
    connect();
    await contains(field(1, 2)).click();
    await press("Enter");
    await animationFrame();
    expect(saves).toEqual(["2030-01-09 6"]);
    expect(field(1, 2)).toHaveValue("6:00");
    expect(field(1, 2)).not.toHaveClass("pan_cell_wrong");
    expect.verifyErrors([/./]);
});

test.tags("desktop");
test("what was not saved is sent when the connection is back", async () => {
    expect.errors(2);
    const connect = await openWithoutConnection();
    await type(1, 2, "6");
    await type(1, 3, "7");
    await animationFrame();
    await advanceTime(5000);
    await animationFrame();
    expect(saves).toEqual([]);
    connect();
    await advanceTime(5000);
    await animationFrame();
    await animationFrame();
    expect(saves).toEqual(["2030-01-09 6", "2030-01-10 7"]);
    expect(".pan_cell_wrong").toHaveCount(0);
    expect.verifyErrors([/./, /./]);
});

test.tags("desktop");
test("asks before the week goes while something is not saved", async () => {
    await open();
    await type(1, 2, "8x");
    await animationFrame();
    expect(field(1, 2)).toHaveAttribute("title", "Type hours as 7:30 or 7.5");
    await contains("button[title='Next Week']").click();
    expect(".modal-title").toHaveText("Not Saved");
    expect(".modal-body").toHaveText("Website, Design, Wednesday 9 January: 8x");
    await contains(".modal-footer button:contains(Stay)").click();
    expect(field(1, 2)).toHaveValue("8x");
    getService("action").doAction({ type: "ir.actions.client", tag: "pan_timesheets.week" });
    await animationFrame();
    expect(".modal-title").toHaveText("Not Saved");
    await contains(".modal-footer button:contains(Discard)").click();
    await animationFrame();
    expect(field(1, 2)).toHaveValue("");
    expect(saves).toEqual([]);
});

test.tags("desktop");
test("what is on its way to the server stays in its cell", async () => {
    await open();
    wait = new Deferred();
    await type(1, 2, "3");
    await animationFrame();
    expect(field(1, 2)).toHaveValue("3");
    expect(field(1, 2)).toHaveClass("text-muted");
    wait.resolve();
    await animationFrame();
    await animationFrame();
    expect(field(1, 2)).toHaveValue("3:00");
    expect(field(1, 2)).not.toHaveClass("text-muted");
});

test.tags("desktop");
test("lines keep their place and the field its focus", async () => {
    onlyUsed = true;
    entries = [{ id: 1, task: 11, date: DAYS[0], value: 8, name: "" }];
    await open();
    entries.push({ id: 5, task: 12, date: DAYS[4], value: 1, name: "" });
    await contains(field(0, 1)).click();
    await contains(field(0, 1)).edit("2", { confirm: "blur" });
    await contains(field(0, 2)).click();
    await animationFrame();
    await animationFrame();
    expect(queryAllTexts(".pan_week_row .pan_week_total")).toEqual(["10:00", "1:00"]);
    expect(field(0, 2)).toBeFocused();
    await type(0, 0, "");
    await type(0, 1, "");
    await animationFrame();
    await animationFrame();
    expect(queryAllTexts(".pan_week_row .pan_week_total")).toEqual(["0:00", "1:00"]);
});

test.tags("desktop");
test("Copy Last Week says how many, and Undo", async () => {
    onRpc("pan.timesheet.week", "copy_last_week", () => {
        entries.push({ id: 9, task: 11, date: DAYS[3], value: 4, name: "" });
        return { copied: 1, undo: { ids: [9], seen: "x" }, week: getWeek() };
    });
    onRpc("pan.timesheet.week", "undo_copy", ({ args }) => {
        expect.step(args);
        entries = entries.filter((line) => line.id !== 9);
        return { changed: false, week: getWeek() };
    });
    await open();
    await contains(".pan_copy").click();
    expect(".o_notification_content").toHaveText("Entries copied: 1");
    expect(".pan_grand_total").toHaveText("15:00");
    await contains(".o_notification_buttons button").click();
    await animationFrame();
    expect.verifySteps([[5, DAYS[0], [9], "x"]]);
    expect(".pan_grand_total").toHaveText("11:00");
    expect(".o_notification").toHaveCount(0);
});

test.tags("desktop");
test("a line somebody cannot write on any more has no fields", async () => {
    locked = [12];
    await open();
    expect(".pan_week_row:eq(0) input").toHaveCount(0);
    expect(".pan_week_row:eq(0) .pan_row_timer").toHaveCount(0);
    expect(".pan_week_row:eq(1) input").toHaveCount(7);
});

test.tags("desktop");
test("the list of entries: Enter saves, a correction stays, a description needs hours", async () => {
    entries[2].value = -0.5;
    await open();
    expect(field(0, 1)).toHaveText("1:302"); // two entries
    await contains(field(0, 1)).click();
    expect(".modal-title").toHaveText("Tuesday 8 January");
    expect(".pan_entry_place").toHaveText("Website / Build");
    await contains(".pan_entry_add").click();
    await contains(".pan_entry:eq(2) .pan_entry_name").edit("Call", { confirm: false });
    await press("Enter");
    await animationFrame();
    expect(saves).toEqual([]);
    expect(".pan_entry:eq(2) .pan_entry_value").toHaveClass("is-invalid");
    await contains(".pan_entry:eq(2) .pan_entry_value").edit("0:45", { confirm: false });
    await press("Enter");
    await animationFrame();
    expect(saves).toEqual(["2030-01-08 2,-0.5,0.75"]);
    expect(".modal").toHaveCount(0);
});

test.tags("desktop");
test("the list of entries: change, delete and add", async () => {
    await open();
    await contains(field(0, 1)).click();
    expect(queryAllValues(".pan_entry_value")).toEqual(["2:00", "1:00"]);
    expect(queryAllValues(".pan_entry_name")).toEqual(["Sketch", ""]);
    await contains(".pan_entry_value:first").edit("2:15", { confirm: false });
    await contains(".pan_entry:eq(1) button").click();
    await contains(".pan_entry_add").click();
    await contains(".pan_entry:eq(1) .pan_entry_value").edit("0:30", { confirm: false });
    await contains(".pan_entry:eq(1) .pan_entry_name").edit("Mail", { confirm: false });
    expect(".pan_entry_total").toHaveText("Total 2:45");
    await contains(".modal-footer .btn-primary").click();
    await animationFrame();
    expect(saves).toEqual(["2030-01-08 2.25,0.5"]);
    expect(entries.filter((line) => line.date === DAYS[1]).map((line) => line.name)).toEqual(["Sketch", "Mail"]);
});

test.tags("desktop");
test("a day that is approved cannot be typed in", async () => {
    closed = [DAYS[0], DAYS[1]];
    await open();
    expect("input" + field(1, 0)).toHaveCount(0);
    expect("input" + field(1, 1)).toHaveCount(0);
    expect("input" + field(1, 2)).toHaveCount(1);
    expect(".badge").toHaveText("Partly Approved");
    await contains(field(1, 0)).click();
    expect(".pan_entry_value").not.toBeEnabled();
    expect(".modal-footer .btn").toHaveText("Close");
});

test.tags("mobile");
test("on a phone one day at a time", async () => {
    await open();
    expect(".pan_week_table").toHaveCount(0);
    expect(".pan_day_tab").toHaveCount(7);
    expect(".pan_day_tab.active").toHaveText(/9/);
    await contains(".pan_day_tab:eq(0)").click();
    expect(".pan_day_total").toHaveText("8:00");
    await type(0, 0, "1,5");
    await animationFrame();
    expect(saves).toEqual(["2030-01-07 1.5"]);
    expect(".pan_day_total").toHaveText("9:30");
    expect(".pan_grand_total").toHaveText("12:30");
    const { clientWidth, scrollWidth } = document.documentElement;
    expect(scrollWidth).toBe(clientWidth);
});

test.tags("desktop");
test("the timer: starts, counts, asks after a long time and stops", async () => {
    const running = { id: 7, project: PROJECT, task: DESIGN, name: "", seconds: 0, day: "2030-01-08" };
    let ask = false;
    // Hoot moves its timers on, not this clock.
    let clock = 5000;
    patchWithCleanup(browser, { performance: { now: () => clock } });
    onRpc("pan.timesheet.timer", "start_timer", ({ args }) => {
        expect.step(`start ${args}`);
        return { timer: running, changed: false, ask: false };
    });
    onRpc("pan.timesheet.timer", "stop_timer", ({ args }) => {
        expect.step(`stop ${args}`);
        if (ask && args.length === 1) {
            return { timer: { ...running, seconds: 50000 }, changed: false, ask: true };
        }
        return { timer: false, changed: false, ask: false };
    });
    onRpc("pan.timesheet.timer", "get_timer", () => running);
    await open();
    await contains(".pan_week_row:eq(1) .pan_row_timer", { visible: false }).click();
    expect.verifySteps(["start 1,11,false,false"]);
    clock += 65000;
    await advanceTime(1000);
    await animationFrame();
    expect(".pan_timer_toggle").toHaveText("0:01:05");
    ask = true;
    await contains(".pan_row_timing").click();
    expect.verifySteps(["stop 7"]);
    expect(".modal-title").toHaveText("How long did you work?");
    expect(".modal .form-label").toHaveText("Hours on Tuesday 8 January");
    await contains(".modal input").edit("25", { confirm: false });
    await contains(".modal-footer .btn-primary").click();
    expect.verifySteps([]);
    await contains(".modal input").edit("6:30", { confirm: false });
    await contains(".modal-footer .btn-primary").click();
    expect.verifySteps(["stop 7,6.5"]);
    await animationFrame();
    expect(".pan_row_timing").toHaveCount(0);
    expect(getMockEnv().services.pan_timer.state.timer).toBe(false);
});

test.tags("desktop");
test("the timer: another day when its own was approved meanwhile, and no start on an approved day", async () => {
    const running = { id: 7, project: PROJECT, task: DESIGN, name: "", seconds: 60, day: DAYS[2] };
    patchWithCleanup(session, { pan_timer: running });
    closed = [DAYS[2]];
    onRpc("pan.timesheet.timer", "get_timer", () => running);
    onRpc("pan.timesheet.timer", "stop_timer", ({ args }) => {
        expect.step(args);
        const answer = { timer: running, changed: false, ask: false, closed: false };
        return args.length === 1
            ? { ...answer, closed: { day: DAYS[2], next: DAYS[3] } }
            : { ...answer, timer: false };
    });
    await open();
    expect(".pan_row_timer").toHaveCount(1);
    await contains(".pan_row_timing").click();
    expect(".modal-body p").toHaveText("Your hours on Wednesday 9 January are approved.");
    await contains(".modal-footer .btn-primary").click();
    await animationFrame();
    expect.verifySteps([[7], [7, null, DAYS[3]]]);
    expect(".pan_row_timer").toHaveCount(0);
});

test.tags("mobile");
test("the timer on a phone has the whole screen", async () => {
    onRpc("pan.timesheet.timer", "get_timer", () => false);
    await open();
    await contains(".pan_timer_toggle").click();
    expect(".modal .pan_timer_field").toHaveCount(2);
    expect(".modal-title").toHaveText("Timer");
});

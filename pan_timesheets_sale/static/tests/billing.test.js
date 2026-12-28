// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { beforeEach, expect, test } from "@odoo/hoot";
import { queryAllTexts } from "@odoo/hoot-dom";
import { animationFrame, Deferred, mockDate } from "@odoo/hoot-mock";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import {
    contains,
    getService,
    mountWithCleanup,
    onRpc,
    patchWithCleanup,
} from "@web/../tests/web_test_helpers";
import { session } from "@web/session";
import { WebClient } from "@web/webclient/webclient";

defineMailModels();

const DAYS = ["07", "08", "09", "10", "11", "12", "13"].map((day) => `2030-01-${day}`);
const BOB = { id: 6, name: "Bob", value: 90 };
const ANN = { id: 5, name: "Ann", value: 62.5, is_own: true, percent: 52 };
let billing, asked;

function getWeek() {
    return {
        first: DAYS[0],
        last: DAYS[6],
        today: "2030-01-09",
        previous: "2029-12-31",
        next: "2030-01-14",
        employee: { id: 5, name: "Ann" },
        is_own: true,
        most: 24,
        unit: "hours",
        days: DAYS.map((date) => ({ date, expected: 8, closed: false })),
        rows: [],
        empty: "empty",
        can_approve: false,
        can_reopen: false,
        state: "open",
        approvals: [],
        waiting: false,
        seen: "",
        ...(billing && { billing }),
    };
}

beforeEach(() => {
    mockDate("2030-01-09 10:00:00");
    patchWithCleanup(session, { pan_timer: false });
    asked = [];
    billing = {
        month: "2030-01-01",
        billable: 62.5,
        billable_approved: 40,
        total: 98,
        total_approved: 60,
        target: 120,
        percent: 52,
    };
    onRpc("pan.timesheet.week", "get_week", () => getWeek());
});

async function open() {
    await mountWithCleanup(WebClient);
    await getService("action").doAction({ type: "ir.actions.client", tag: "pan_timesheets.week" });
    await animationFrame();
}

test("billable hours against the target, red below it", async () => {
    await open();
    expect(".pan_billing_month").toHaveText("January 2030");
    expect(".pan_billing_billable").toHaveText("62:30");
    expect(".pan_billing_target").toHaveText("120:00");
    expect(".pan_billing_percent").toHaveText("52%");
    expect(".pan_billing_percent").toHaveClass("text-danger");
    expect(".pan_billing_billable_approved").toHaveText("40:00");
    expect(".pan_billing_total").toHaveText("98:00");
    expect(".pan_billing_top").toHaveCount(0);
});

test("green when it is reached", async () => {
    billing.percent = 100;
    await open();
    expect(".pan_billing_percent").toHaveClass("text-success");
});

test("without a target only the hours", async () => {
    Object.assign(billing, { target: 0, percent: 0 });
    await open();
    expect(".pan_billing_billable").toHaveText("62:30");
    expect(".pan_billing_percent").toHaveCount(0);
});

test("nothing there while the setting is off", async () => {
    billing = false;
    await open();
    expect(".pan_week_body").toHaveCount(1);
    expect(".pan_billing").toHaveCount(0);
});

test("the first three open everybody, once, by rate or by all hours, with a tip", async () => {
    billing.top = [BOB, ANN];
    const wait = new Deferred();
    onRpc("pan.timesheet.week", "get_leaderboard", async ({ args }) => {
        asked.push(args);
        await wait;
        return {
            month: "2030-01-01",
            unit: "hours",
            rate: [BOB, ANN],
            total: [{ ...ANN, value: 98, percent: undefined }, BOB],
            tip: "Write your hours.",
        };
    });
    await open();
    expect(".pan_billing_top img").toHaveCount(2);
    await contains(".pan_billing_top").click();
    expect(".pan_billing_top").toHaveAttribute("disabled");
    wait.resolve();
    await animationFrame();
    await animationFrame();
    expect(asked).toEqual([["2030-01-01", "month"]]);
    expect(".modal-title").toHaveText("Leaderboard, January 2030");
    expect(queryAllTexts(".pan_leaderboard_hours")).toEqual(["90:00", "62:30"]);
    expect(queryAllTexts(".pan_leaderboard_percent")).toEqual(["52%"]);
    expect(".pan_leaderboard_tip").toHaveText(/Write your hours\./);
    await contains(".pan_leaderboard_kind").select("total");
    expect(queryAllTexts(".pan_leaderboard_hours")).toEqual(["98:00", "90:00"]);
    expect(".pan_leaderboard_percent").toHaveCount(0);
});

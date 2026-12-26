// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { beforeEach, describe, expect, test } from "@odoo/hoot";
import { makeMockEnv, patchWithCleanup } from "@web/../tests/web_test_helpers";
import { localization } from "@web/core/l10n/localization";
import { formatClock, formatPeriod, formatValue, parseValue } from "@pan_timesheets/format";
import { withAdded } from "@pan_timesheets/week/week";

describe.current.tags("headless");
beforeEach(() => makeMockEnv());

test("hours as people type them", () => {
    for (const [text, value] of [
        ["7:30", 7.5],
        ["7.5", 7.5],
        ["7,5", 7.5],
        [" 8 ", 8],
        [":15", 0.25],
        [",25", 0.25],
        ["7:", null],
        ["", 0],
        ["0", 0],
        ["abc", null],
        ["-2", null],
        ["1:75", null],
        ["1:2:3", null],
        ["1e3", null],
        ["7 30", null],
    ]) {
        expect(parseValue(text, "hours")).toBe(value, { message: `"${text}"` });
    }
});

test("days have no colon", () => {
    expect(parseValue("0,5", "days")).toBe(0.5);
    expect(parseValue("1:30", "days")).toBe(null);
});

test("values as they are shown", () => {
    patchWithCleanup(localization, { decimalPoint: "," });
    expect(formatValue(7.5, "hours")).toBe("7:30");
    expect(formatValue(1 / 3, "hours")).toBe("0:20");
    expect(formatValue(0.9999, "hours")).toBe("1:00");
    expect(formatValue(-1.25, "hours")).toBe("-1:15");
    expect(formatValue(-0.0001, "hours")).toBe("0:00");
    expect(formatValue(40, "hours")).toBe("40:00");
    expect(formatValue(0.5, "days")).toBe("0,5");
    expect(formatValue(0.1 + 0.2, "days")).toBe("0,3");
    expect(formatClock(3723.9)).toBe("1:02:03");
});

test("a period says only what differs", () => {
    expect(formatPeriod("2030-01-07", "2030-01-13")).toBe("7 – 13 January 2030");
    expect(formatPeriod("2030-01-28", "2030-02-03")).toBe("28 January – 3 February 2030");
    expect(formatPeriod("2029-12-31", "2030-01-06")).toBe("31 December 2029 – 6 January 2030");
});

test("a line that was added is there once", () => {
    const row = (project, task) => ({ project: { id: project }, task: task && { id: task } });
    expect(withAdded([row(1, 2)], [row(1, 2), row(1, false)])).toEqual([row(1, 2), row(1, false)]);
});

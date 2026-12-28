// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { _t } from "@web/core/l10n/translation";
import { formatValue, wrongReason } from "../format";

const LETTERS = "abcdefghijklmnopqrstuvwxyz";
const OFF = "pan_timesheets.letters_off";

/** The entries of a cell with this much more: on the one without a description, on the only one, or on a new one. */
export function addStep(cell, step) {
    const all = cell ? cell.lines : [];
    const lines = all
        .filter((line) => !line.locked)
        .map(({ id, value, name }) => ({ id, value, name }));
    const line = lines.find(({ name }) => !name) || (all.length === 1 && lines[0]);
    if (line) {
        line.value += step;
    } else {
        lines.push({ id: false, value: step, name: "" });
    }
    return lines;
}

/**
 * A letter for every line of the own week with today in it: it starts and stops the timer there, and with Shift it adds
 * a step to today. Odoo's hotkeys do not work while somebody types or a dialog is open, and its own have Alt or
 * Control in them. Whoever talks to the computer, or hits keys by accident, turns the letters off.
 */
export function useRowKeys(week) {
    const state = useState({ isOff: Boolean(browser.localStorage.getItem(OFF)) });
    const canUse = (row) =>
        !state.isOff &&
        !week.env.isSmall &&
        week.week.employee &&
        week.canStart &&
        Boolean(row) &&
        (!row.locked || week.isTiming(row));

    function add(row) {
        const date = week.week.today;
        const draft = week.state.drafts[week.cellKey(row, date)];
        if (draft && draft.status !== "saving") {
            // What was typed there is not saved, and says why: first that.
            week.focus(week.rows.indexOf(row), week.week.days.findIndex((d) => d.date === date));
            return;
        }
        const { step, most, unit } = week.week;
        const cell = week.getCell(row, date);
        const reason = wrongReason((cell ? cell.value : 0) + step, unit, most);
        if (reason) {
            week.notification.add(reason, { type: "warning" });
            return;
        }
        return week.save(row, date, cell && cell.seen, (now) => addStep(now, step));
    }

    [...LETTERS].forEach((letter, index) => {
        const getRow = () => week.rows[index];
        useHotkey(letter, () => week.toggleTimer(getRow(), {}), {
            isAvailable: () => canUse(getRow()),
        });
        useHotkey(`shift+${letter}`, () => add(getRow()), {
            isAvailable: () => canUse(getRow()) && !getRow().locked,
        });
    });

    return {
        state,
        letterOf: (row) => (canUse(row) && LETTERS[week.rows.indexOf(row)]?.toUpperCase()) || "",
        get isShown() {
            return Boolean(week.week.employee) && week.canStart;
        },
        get hint() {
            const step = formatValue(week.week.step, week.week.unit);
            return _t("Letter: start or stop. Shift and the letter: add %s.", step);
        },
        toggle() {
            state.isOff = !state.isOff;
            if (state.isOff) {
                browser.localStorage.setItem(OFF, "1");
            } else {
                browser.localStorage.removeItem(OFF);
            }
        },
    };
}

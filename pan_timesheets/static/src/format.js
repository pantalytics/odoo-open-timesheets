// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { localization } from "@web/core/l10n/localization";
import { deserializeDate } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";

export const MOST_HOURS = 24;

/** Hours as 7:30, days as 0.5, in the numbers of the user's language. */
export function formatValue(value, unit) {
    if (unit === "days") {
        const text = String(Math.round(value * 100) / 100);
        return text.replace(".", localization.decimalPoint);
    }
    const minutes = Math.round(Math.abs(value) * 60);
    const sign = value < 0 && minutes ? "-" : "";
    return `${sign}${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`;
}

/** What somebody types: 7:30, 7.5, 7,5, 8h or 7h30. Nothing is 0, and null is not a number of hours or days. */
export function parseValue(text, unit) {
    let typed = text.trim();
    if (!typed) {
        return 0;
    }
    if (unit !== "days") {
        // The u of uur is an h here.
        typed = typed.replace(/^(\d{1,2}) ?[uh] ?(\d{1,2})$/i, "$1:$2").replace(/(\d) ?[uh]$/i, "$1");
    }
    const clock = unit !== "days" && typed.match(/^(\d{0,2}):(\d{1,2})$/);
    if (clock) {
        const minutes = Number(clock[2].padEnd(2, "0"));
        return minutes < 60 ? Number(clock[1] || 0) + minutes / 60 : null;
    }
    return /^(\d+([.,]\d*)?|[.,]\d+)$/.test(typed) ? Number(typed.replace(",", ".")) : null;
}

/** Why a value that was typed cannot be saved, or nothing. */
export function wrongReason(value, unit, most) {
    if (value === null) {
        return unit === "days" ? _t("Type days as 1 or 0.5") : _t("Type hours as 7:30 or 7.5");
    }
    return value > most ? _t("At most %s a day", formatValue(most, unit)) : "";
}

/** Seconds as 1:02:03. */
export function formatClock(seconds) {
    const total = Math.max(0, Math.floor(seconds));
    const two = (number) => String(number).padStart(2, "0");
    return `${Math.floor(total / 3600)}:${two(Math.floor(total / 60) % 60)}:${two(total % 60)}`;
}

/** 7 – 13 January 2030, with what the first and the last day do not share. */
export function formatPeriod(first, last) {
    const [from, to] = [deserializeDate(first), deserializeDate(last)];
    const format = !from.hasSame(to, "year")
        ? "d MMMM yyyy"
        : from.hasSame(to, "month")
          ? "d"
          : "d MMMM";
    return `${from.toFormat(format)} – ${to.toFormat("d MMMM yyyy")}`;
}

/** Where hours are: Website / Design. Of a timer on a record of another app the name of that. */
export function formatPlace({ project, task, source }) {
    if (source) {
        return source.name;
    }
    return [project && project.name, task && task.name].filter(Boolean).join(" / ");
}

export function sum(numbers) {
    return numbers.reduce((total, number) => total + (number || 0), 0);
}

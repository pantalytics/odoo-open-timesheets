// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { browser } from "@web/core/browser/browser";
import { deserializeDate } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { formatPeriod } from "./format";

const SCALES = {
    day: { description: _t("Day") },
    week: { description: _t("Week") },
    month: { description: _t("Month") },
};

/** These of them, for the selector of the calendar. */
export function getScales(...names) {
    return Object.fromEntries(names.map((name) => [name, SCALES[name]]));
}

/** The scale of last time in this browser, of each screen its own. */
export function rememberedScale(screen, scales) {
    const scale = browser.localStorage.getItem(`pan_timesheets.${screen}.scale`);
    return Object.hasOwn(scales, scale || "") ? scale : "week";
}

export function rememberScale(screen, scale) {
    browser.localStorage.setItem(`pan_timesheets.${screen}.scale`, scale);
}

/** What the arrows beside Today do. */
export function periodTitles(scale) {
    const titles = {
        day: [_t("Previous Day"), _t("Next Day")],
        month: [_t("Previous Month"), _t("Next Month")],
    };
    const [previousTitle, nextTitle] = titles[scale] || [_t("Previous Week"), _t("Next Week")];
    return { previousTitle, nextTitle };
}

/** Tuesday 8 January 2030, January 2030, or 7 – 13 January 2030. */
export function formatScale(scale, first, last) {
    const formats = { day: "cccc d MMMM yyyy", month: "LLLL yyyy" };
    return formats[scale]
        ? deserializeDate(first).toFormat(formats[scale])
        : formatPeriod(first, last);
}

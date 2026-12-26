// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { browser } from "@web/core/browser/browser";
import { router } from "@web/core/browser/router";

// The day in the link of a mail, or of the page that is reloaded: for the first screen only.
let day = new URL(browser.location.href).searchParams.get("day");

export function takeStartDay() {
    const start = /^\d{4}-\d{2}-\d{2}$/.test(day || "") ? day : false;
    day = null;
    return start;
}

export function keepDay(first) {
    router.replaceState({ day: first });
}

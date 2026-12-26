// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { browser } from "@web/core/browser/browser";
import { router, routerBus } from "@web/core/browser/router";
import { user } from "@web/core/user";

// The day in the link of a mail, or of the page that is reloaded: for the first screen after that only.
const link = new URL(browser.location.href).searchParams;
let day = link.get("day");
// Back and Forward start the page again, on the week that was left. A menu starts on this week.
routerBus.addEventListener("ROUTE_CHANGE", () => (day = router.current.day));

/** The company a mail is about comes first, before anything is asked from the server. */
export function useCompany(id) {
    const active = user.activeCompanies.map((company) => company.id);
    if (user.allowedCompanies.some((company) => company.id === id) && active[0] !== id) {
        user.activateCompanies([id, ...active.filter((other) => other !== id)], {
            includeChildCompanies: false,
            reload: false,
        });
    }
}
if (link.has("company")) {
    useCompany(Number(link.get("company")));
}

export function takeStartDay() {
    const start = /^\d{4}-\d{2}-\d{2}$/.test(day || "") ? String(day) : false;
    day = null;
    return start;
}

export function keepDay(first) {
    router.replaceState({ day: first, company: undefined });
}

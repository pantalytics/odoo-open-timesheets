// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { EventBus, reactive } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { session } from "@web/session";
import { ClosedDayDialog } from "./closed_day_dialog";
import { LongTimerDialog } from "./long_timer_dialog";

const MODEL = "pan.timesheet.timer";

/**
 * The timer of this user. The server has it; this shows it, and hears from the server when another tab changes it.
 * The bus says STOPPED when a timer became hours or was discarded, here or in another tab.
 */
export const timerService = {
    dependencies: ["bus_service", "dialog", "notification", "orm"],
    start(env, { bus_service, dialog, notification, orm }) {
        const bus = new EventBus();
        const state = reactive({ timer: false, enabled: session.pan_timer !== undefined });
        let since = 0;

        function show(timer) {
            const before = state.timer;
            since = browser.performance.now();
            state.timer = timer;
            if (before && before.id !== timer.id) {
                bus.trigger("STOPPED");
            }
        }

        /** Stop with the answers to what was asked, and then do what it was stopped for. */
        async function finish(args, again) {
            const answer = await handle(orm.call(MODEL, "stop_timer", args), again, args[1]);
            const isDone = !answer.changed && !answer.ask && !answer.closed;
            return isDone && again ? again() : answer;
        }

        async function handle(call, again, hours = false) {
            const result = await call;
            show(result.timer);
            if (result.changed) {
                notification.add(_t("The timer was changed in another tab."), { type: "warning" });
            } else if (result.ask) {
                dialog.add(LongTimerDialog, {
                    seconds: result.timer.seconds,
                    day: result.timer.day,
                    onConfirm: (hours) => finish([result.timer.id, hours], again),
                });
            } else if (result.closed) {
                dialog.add(ClosedDayDialog, {
                    ...result.closed,
                    onConfirm: (day) => finish([result.timer.id, hours || null, day], again),
                });
            }
            return result;
        }

        const service = {
            bus,
            state,
            /** By the clock of the server: this computer only counts on from what it said. */
            getSeconds() {
                return state.timer
                    ? state.timer.seconds + (browser.performance.now() - since) / 1000
                    : 0;
            },
            async refresh() {
                show(await orm.silent.call(MODEL, "get_timer"));
            },
            start(projectId, taskId, name) {
                const values = [projectId || false, taskId || false, name || false];
                const start = () =>
                    handle(
                        orm.call(MODEL, "start_timer", [...values, state.timer.id || false]),
                        start
                    );
                return start();
            },
            update(projectId, taskId, name) {
                const values = [state.timer.id, projectId || false, taskId || false, name || false];
                return handle(orm.call(MODEL, "update_timer", values));
            },
            stop() {
                return handle(orm.call(MODEL, "stop_timer", [state.timer.id]));
            },
            discard() {
                return handle(orm.call(MODEL, "discard_timer", [state.timer.id]));
            },
        };
        if (state.enabled) {
            show(session.pan_timer);
            bus_service.subscribe("pan_timesheets.timer", ({ timer }) => show(timer));
            bus_service.start();
            // A computer that slept, or missed a message.
            browser.addEventListener("focus", () => service.refresh().catch(() => {}));
        }
        return service;
    },
};

registry.category("services").add("pan_timer", timerService);

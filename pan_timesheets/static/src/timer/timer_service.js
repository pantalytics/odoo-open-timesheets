// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { EventBus, reactive } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { session } from "@web/session";
import { formatClock, formatPlace } from "../format";
import { ClosedDayDialog } from "./closed_day_dialog";
import { LongTimerDialog } from "./long_timer_dialog";

const MODEL = "pan.timesheet.timer";

/**
 * The timer of this user. The server has it; this shows it, and hears from the server when another tab changes it.
 * The bus says STOPPED when a timer became hours or was discarded, here or in another tab.
 */
export const timerService = {
    dependencies: ["action", "bus_service", "dialog", "notification", "orm"],
    start(env, { action, bus_service, dialog, notification, orm }) {
        const bus = new EventBus();
        const state = reactive({ timer: false, enabled: session.pan_timer !== undefined });
        let since = 0;
        // The last change of the project or the description, as long as it is on its way.
        let saving = null;

        function show(timer) {
            const before = state.timer;
            since = browser.performance.now();
            state.timer = timer;
            if (before && before.id !== timer.id) {
                bus.trigger("STOPPED");
            }
        }

        /** Whether what was typed is saved: the timer does not stop before that. */
        async function isSaved() {
            try {
                await saving;
                return true;
            } catch {
                return false; // and the screen said why
            }
        }

        // Start or Stop, as long as it has no answer: a second click is the same one.
        let running = null;
        function once(ask) {
            if (!running) {
                const forget = () => (running = null);
                running = ask();
                running.then(forget, forget);
            }
            return running;
        }

        function refused() {
            return { timer: state.timer, changed: false, ask: false, closed: false };
        }

        function confirmDiscard(id, after) {
            dialog.add(ConfirmationDialog, {
                title: _t("Discard Timer"),
                body: _t("The time is not saved: %s", formatClock(service.getSeconds())),
                confirmLabel: _t("Discard"),
                confirm: async () => {
                    const { changed } = await handle(orm.call(MODEL, "discard_timer", [id]));
                    return !changed && after ? after() : undefined;
                },
                cancel: () => {},
            });
        }

        /** Stop with the answers to what was asked, and then do what it was stopped for. */
        async function finish(args, again) {
            const answer = await handle(orm.call(MODEL, "stop_timer", args), again, args[1]);
            if (answer.changed || answer.ask || answer.closed) {
                return answer;
            }
            const result = again ? await again() : answer;
            if (args[2]) {
                // On another day than somebody is used to: show where the hours went.
                await action.doAction("pan_timesheets.action_week", {
                    additionalContext: { pan_day: args[2] },
                    clearBreadcrumbs: true,
                });
            }
            return result;
        }

        async function handle(call, again, hours = false) {
            const result = await call;
            show(result.timer);
            if (result.changed) {
                notification.add(_t("The timer was changed in another tab."), { type: "warning" });
            } else if (result.ask) {
                dialog.add(LongTimerDialog, {
                    place: formatPlace(result.timer),
                    seconds: result.timer.seconds,
                    day: result.timer.day,
                    onConfirm: (hours) => finish([result.timer.id, hours], again),
                    onDiscard: (close) =>
                        confirmDiscard(result.timer.id, () => {
                            close();
                            return again && again();
                        }),
                });
            } else if (result.closed) {
                dialog.add(ClosedDayDialog, {
                    ...result.closed,
                    place: formatPlace(result.timer),
                    hours: hours || result.closed.hours,
                    onConfirm: (day) =>
                        finish([result.timer.id, hours || result.closed.hours, day], again),
                });
            }
            return result;
        }

        const service = {
            bus,
            state,
            /** By the clock of the server: this computer only counts on from what it said. */
            getSeconds() {
                if (!state.timer) {
                    return 0;
                }
                const passed = state.timer.paused ? 0 : (browser.performance.now() - since) / 1000;
                return state.timer.seconds + passed;
            },
            async refresh() {
                show(await orm.silent.call(MODEL, "get_timer"));
            },
            /** The project to start on, or false. */
            getDefaultProject() {
                return orm.silent.call(MODEL, "get_default_project");
            },
            /** On a project and task, or on a record of another app: {model, id}. */
            start(projectId, taskId, name, source) {
                const more = source ? [source] : [];
                const values = [projectId || false, taskId || false, name || false];
                const start = () =>
                    handle(
                        orm.call(MODEL, "start_timer", [...values, state.timer.id || false, ...more]),
                        start
                    );
                return once(async () => ((await isSaved()) ? start() : refused()));
            },
            update(projectId, taskId, name) {
                const values = [state.timer.id, projectId || false, taskId || false, name || false];
                const before = saving;
                const mine = (async () => {
                    await before?.catch(() => {});
                    return handle(orm.call(MODEL, "update_timer", values));
                })();
                saving = mine;
                const forget = () => (saving = saving === mine ? null : saving);
                mine.then(forget, forget);
                return mine;
            },
            stop() {
                const { id } = state.timer;
                return once(async () =>
                    (await isSaved()) ? handle(orm.call(MODEL, "stop_timer", [id])) : refused()
                );
            },
            discard() {
                confirmDiscard(state.timer.id);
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

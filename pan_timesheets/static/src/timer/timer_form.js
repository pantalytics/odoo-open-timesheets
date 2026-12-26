// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, onWillUnmount, useEffect, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { RecordSelector } from "@web/core/record_selectors/record_selector";
import { useService } from "@web/core/utils/hooks";
import { formatClock } from "../format";
import { PROJECT_DOMAIN, taskDomain } from "../week/line_dialog";

/** The time of the timer as text, every second. */
export function useClock(timer) {
    const timerState = useState(timer.state);
    const clock = useState({ text: "" });
    const tick = () => {
        clock.text = timer.state.timer ? formatClock(timer.getSeconds()) : "";
    };
    useEffect(tick, () => [timerState.timer]);
    const interval = browser.setInterval(tick, 1000);
    onWillUnmount(() => browser.clearInterval(interval));
    return clock;
}

/** Start, stop and describe the timer. */
export class TimerForm extends Component {
    static template = "pan_timesheets.TimerForm";
    static components = { RecordSelector };
    static props = { close: Function };

    setup() {
        this.timer = useService("pan_timer");
        this.dialog = useService("dialog");
        this.timerState = useState(this.timer.state);
        this.clock = useClock(this.timer);
        this.state = useState({ projectId: false, taskId: false, name: "" });
        useEffect(
            (timer) => {
                this.state.projectId = timer ? timer.project && timer.project.id : false;
                this.state.taskId = timer ? timer.task && timer.task.id : false;
                this.state.name = timer ? timer.name : "";
            },
            () => [this.timerState.timer]
        );
        this.projectDomain = PROJECT_DOMAIN;
    }

    get taskDomain() {
        return taskDomain(this.state.projectId);
    }

    setProject(projectId) {
        this.state.projectId = projectId;
        this.state.taskId = false;
        return this.save();
    }

    setTask(taskId) {
        this.state.taskId = taskId;
        return this.save();
    }

    async save() {
        if (this.timerState.timer) {
            const { projectId, taskId, name } = this.state;
            await this.timer.update(projectId, taskId, name);
        }
    }

    async start() {
        const { projectId, taskId, name } = this.state;
        await this.timer.start(projectId, taskId, name);
        this.props.close();
    }

    async stop() {
        const result = await this.timer.stop();
        if (!result.timer || result.ask || result.closed) {
            this.props.close();
        }
    }

    discard() {
        const seconds = this.timer.getSeconds();
        this.props.close();
        this.dialog.add(ConfirmationDialog, {
            title: _t("Discard Timer"),
            body: _t("The time is not saved: %s", formatClock(seconds)),
            confirmLabel: _t("Discard"),
            confirm: () => this.timer.discard(),
            cancel: () => {},
        });
    }
}

/** The same on a phone, where a list of projects needs the whole screen. */
export class TimerDialog extends Component {
    static template = "pan_timesheets.TimerDialog";
    static components = { Dialog, TimerForm };
    static props = { close: Function };
}

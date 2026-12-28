// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, onWillUnmount, useEffect, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { Dialog } from "@web/core/dialog/dialog";
import { RecordSelector } from "@web/core/record_selectors/record_selector";
import { useAutofocus, useService } from "@web/core/utils/hooks";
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
        this.timerState = useState(this.timer.state);
        this.clock = useClock(this.timer);
        this.state = useState({ projectId: false, taskId: false, name: "" });
        // Ready for Enter.
        useAutofocus({ refName: "description" });
        this.loading = null;
        useEffect(
            (timer) => {
                if (this.isDirty && timer && timer.id === this.shown) {
                    return; // an answer about what was there before
                }
                this.shown = timer && timer.id;
                this.state.projectId = timer ? timer.project && timer.project.id : false;
                this.state.taskId = timer ? timer.task && timer.task.id : false;
                this.state.name = timer ? timer.name : "";
                if (!timer) {
                    this.loading = this.loadDefault();
                }
            },
            () => [this.timerState.timer]
        );
        this.projectDomain = PROJECT_DOMAIN;
    }

    async loadDefault() {
        let project = false;
        try {
            project = await this.timer.getDefaultProject();
        } catch {
            return; // nothing is chosen then
        }
        if (project && !this.timerState.timer && !this.isDirty) {
            this.state.projectId = project.id;
        }
    }

    /** What decides the project and the task, such as a ticket. */
    get source() {
        const { source, project } = this.timerState.timer || {};
        return Boolean(project) && source;
    }

    /** Enter starts and stops, except on a button, which says itself what it does. */
    onKeydown(ev) {
        if (ev.key === "Enter" && !ev.isComposing && !ev.repeat && !ev.target.closest("button")) {
            ev.preventDefault();
            return this.timerState.timer ? this.stop() : this.start();
        }
    }

    get taskDomain() {
        return taskDomain(this.state.projectId);
    }

    setProject(projectId) {
        this.state.projectId = projectId;
        this.state.taskId = false;
        this.touch();
        return this.save();
    }

    setTask(taskId) {
        this.state.taskId = taskId;
        this.touch();
        return this.save();
    }

    touch() {
        this.isDirty = {};
    }

    async save() {
        if (this.timerState.timer) {
            const { projectId, taskId, name } = this.state;
            const dirty = this.isDirty;
            this.isSaving = true;
            try {
                await this.timer.update(projectId, taskId, name);
                this.isDirty = this.isDirty === dirty ? false : this.isDirty;
            } finally {
                this.isSaving = false;
            }
        }
    }

    async start() {
        await this.loading;
        const { projectId, taskId, name } = this.state;
        await this.timer.start(projectId, taskId, name);
        this.isDirty = false;
        this.props.close();
    }

    async stop() {
        if (this.isDirty && !this.isSaving) {
            await this.save(); // it was not saved the first time
        }
        const result = await this.timer.stop();
        if (!result.timer || result.ask || result.closed) {
            this.props.close();
        }
    }

    discard() {
        this.props.close();
        this.timer.discard();
    }
}

/** The same on a phone, where a list of projects needs the whole screen. */
export class TimerDialog extends Component {
    static template = "pan_timesheets.TimerDialog";
    static components = { Dialog, TimerForm };
    static props = { close: Function };
}

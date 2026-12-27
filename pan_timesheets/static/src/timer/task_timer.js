// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

/** Start and Stop on a task: the same timer as in the top bar. */
export class TaskTimer extends Component {
    static template = "pan_timesheets.TaskTimer";
    static props = { ...standardWidgetProps };

    setup() {
        this.timer = useService("pan_timer");
        this.timerState = useState(this.timer.state);
        this.state = useState({ busy: false });
        useBus(this.timer.bus, "STOPPED", () => this.reload());
    }

    get isRunning() {
        const task = this.timerState.timer && this.timerState.timer.task;
        return Boolean(task) && task.id === this.props.record.resId;
    }

    /** Show the new hours, unless somebody is changing the task. */
    async reload() {
        if (this.props.record.resId && !(await this.props.record.isDirty())) {
            await this.props.record.load();
        }
    }

    start() {
        const project = this.props.record.data.project_id;
        return this.timer.start(project && project.id, this.props.record.resId);
    }

    async toggle(ev) {
        if (ev.detail > 1) {
            return; // the second click of a double one
        }
        this.state.busy = true;
        try {
            if (this.isRunning) {
                await this.timer.stop();
            } else {
                await this.start();
            }
        } finally {
            this.state.busy = false;
        }
    }
}

registry.category("view_widgets").add("pan_task_timer", { component: TaskTimer });

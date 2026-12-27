// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { registry } from "@web/core/registry";
import { TaskTimer } from "./task_timer";

/** Start and Stop on a record of another app that decides the project and task, such as a ticket. */
export class SourceTimer extends TaskTimer {
    get isRunning() {
        const source = this.timerState.timer && this.timerState.timer.source;
        const { resModel, resId } = this.props.record;
        return Boolean(source) && source.model === resModel && source.id === resId;
    }

    start() {
        const { resModel, resId } = this.props.record;
        return this.timer.start(false, false, false, { model: resModel, id: resId });
    }
}

registry.category("view_widgets").add("pan_source_timer", { component: SourceTimer });

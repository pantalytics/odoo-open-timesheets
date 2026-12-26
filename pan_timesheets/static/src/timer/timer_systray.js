// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, useState } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { useDropdownState } from "@web/core/dropdown/dropdown_hooks";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { TimerDialog, TimerForm, useClock } from "./timer_form";

export class TimerSystray extends Component {
    static template = "pan_timesheets.TimerSystray";
    static components = { Dropdown, TimerForm };
    static props = {};

    setup() {
        this.timer = useService("pan_timer");
        this.dialog = useService("dialog");
        this.dropdown = useDropdownState();
        this.timerState = useState(this.timer.state);
        this.clock = useClock(this.timer);
    }

    get title() {
        const { project, task } = this.timerState.timer || {};
        return [project && project.name, task && task.name].filter(Boolean).join(" / ");
    }

    openDialog() {
        this.dialog.add(TimerDialog);
    }
}

registry
    .category("systray")
    .add(
        "pan_timesheets.timer",
        { Component: TimerSystray, isDisplayed: (env) => env.services.pan_timer.state.enabled },
        { sequence: 30 }
    );

// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, onWillUnmount, useEffect, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { useDropdownState } from "@web/core/dropdown/dropdown_hooks";
import { _t } from "@web/core/l10n/translation";
import { RecordSelector } from "@web/core/record_selectors/record_selector";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatClock } from "../format";
import { PROJECT_DOMAIN, taskDomain } from "../week/line_dialog";

export class TimerSystray extends Component {
    static template = "pan_timesheets.TimerSystray";
    static components = { Dropdown, RecordSelector };
    static props = {};

    setup() {
        this.timer = useService("pan_timer");
        this.dialog = useService("dialog");
        this.dropdown = useDropdownState();
        this.timerState = useState(this.timer.state);
        this.state = useState({ clock: "", projectId: false, taskId: false, name: "" });
        useEffect(
            (timer) => {
                this.state.projectId = timer ? timer.project && timer.project.id : false;
                this.state.taskId = timer ? timer.task && timer.task.id : false;
                this.state.name = timer ? timer.name : "";
                this.tick();
            },
            () => [this.timerState.timer]
        );
        const interval = browser.setInterval(() => this.tick(), 1000);
        onWillUnmount(() => browser.clearInterval(interval));
        this.projectDomain = PROJECT_DOMAIN;
    }

    get taskDomain() {
        return taskDomain(this.state.projectId);
    }

    get title() {
        const { project, task } = this.timerState.timer || {};
        return [project && project.name, task && task.name].filter(Boolean).join(" / ");
    }

    tick() {
        this.state.clock = this.timerState.timer ? formatClock(this.timer.getSeconds()) : "";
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
        this.dropdown.close();
    }

    async stop() {
        const result = await this.timer.stop();
        if (!result.timer || result.ask) {
            this.dropdown.close();
        }
    }

    discard() {
        this.dropdown.close();
        this.dialog.add(ConfirmationDialog, {
            title: _t("Discard Timer"),
            body: _t("The time is not saved: %s", formatClock(this.timer.getSeconds())),
            confirmLabel: _t("Discard"),
            confirm: () => this.timer.discard(),
            cancel: () => {},
        });
    }
}

registry
    .category("systray")
    .add(
        "pan_timesheets.timer",
        { Component: TimerSystray, isDisplayed: (env) => env.services.pan_timer.state.enabled },
        { sequence: 30 }
    );

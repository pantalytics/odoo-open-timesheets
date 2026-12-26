// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { RecordSelector } from "@web/core/record_selectors/record_selector";
import { useService } from "@web/core/utils/hooks";

export const PROJECT_DOMAIN = [
    ["allow_timesheets", "=", true],
    ["is_template", "=", false],
];

/** The tasks to write hours on. Without a project there are none to choose from. */
export function taskDomain(projectId) {
    return [
        ["project_id", "=", projectId || 0],
        ["is_closed", "=", false],
    ];
}

/** Choose the project and task of a new line in the week. */
export class LineDialog extends Component {
    static template = "pan_timesheets.LineDialog";
    static components = { Dialog, RecordSelector };
    static props = { onConfirm: Function, close: Function };

    setup() {
        this.names = useService("name");
        this.state = useState({ projectId: false, taskId: false });
        this.projectDomain = PROJECT_DOMAIN;
    }

    get taskDomain() {
        return taskDomain(this.state.projectId);
    }

    setProject(projectId) {
        this.state.projectId = projectId;
        this.state.taskId = false;
    }

    setTask(taskId) {
        this.state.taskId = taskId;
    }

    async load(model, id) {
        if (!id) {
            return false;
        }
        const names = await this.names.loadDisplayNames(model, [id]);
        return { id, name: names[id] };
    }

    async confirm() {
        const { projectId, taskId } = this.state;
        this.props.onConfirm({
            project: await this.load("project.project", projectId),
            task: await this.load("project.task", taskId),
            cells: {},
        });
        this.props.close();
    }
}

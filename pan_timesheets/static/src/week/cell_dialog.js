// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { formatValue, parseValue } from "../format";

/** The entries of one day on one project and task, each with its hours and description. */
export class CellDialog extends Component {
    static template = "pan_timesheets.CellDialog";
    static components = { Dialog };
    static props = {
        title: String,
        unit: String,
        lines: Array,
        readonly: Boolean,
        onConfirm: Function,
        close: Function,
    };

    setup() {
        const lines = this.props.lines.map((line) => ({
            ...line,
            key: line.id,
            text: formatValue(line.value, this.props.unit),
        }));
        this.nextKey = -1;
        this.state = useState({ lines });
        if (!this.props.readonly) {
            this.add(Boolean(lines.length));
        }
    }

    get total() {
        const values = this.state.lines.map((line) => parseValue(line.text, this.props.unit) || 0);
        return formatValue(
            values.reduce((a, b) => a + b, 0),
            this.props.unit
        );
    }

    get canAdd() {
        return !this.props.readonly && this.state.lines.at(-1)?.text;
    }

    add(onlyWhenAllLocked = false) {
        if (!onlyWhenAllLocked || this.state.lines.every((line) => line.locked)) {
            this.state.lines.push({ key: this.nextKey--, text: "", name: "", locked: false });
        }
    }

    remove(line) {
        this.state.lines = this.state.lines.filter((other) => other !== line);
    }

    async confirm() {
        let wrong = false;
        const lines = [];
        for (const line of this.state.lines.filter((line) => !line.locked)) {
            const typed = parseValue(line.text, this.props.unit);
            line.wrong = typed === null;
            wrong = wrong || line.wrong;
            // 0:20 of a third of an hour: what was not typed goes back as it came.
            const same = line.id && line.text === formatValue(line.value, this.props.unit);
            lines.push({ id: line.id || false, value: same ? line.value : typed, name: line.name });
        }
        if (!wrong) {
            await this.props.onConfirm(lines);
            this.props.close();
        }
    }
}

// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { formatValue, parseValue, wrongReason } from "../format";

/** The entries of one day on one project and task, each with its hours and description. */
export class CellDialog extends Component {
    static template = "pan_timesheets.CellDialog";
    static components = { Dialog };
    static props = {
        title: String,
        name: String,
        unit: String,
        most: Number,
        lines: Array,
        readonly: Boolean,
        canAdd: Boolean,
        onConfirm: Function,
        // Gets what the screen below needs to ask about it: {isChanged, getText, saving, close}.
        onOpened: Function,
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
        if (!this.props.readonly && this.props.canAdd) {
            this.add(Boolean(lines.length));
        }
        this.before = this.typed;
        this.opened = {
            isChanged: () => this.typed !== this.before,
            getText: () => this.text,
            saving: null,
            close: () => this.props.close(),
        };
        this.props.onOpened(this.opened);
    }

    get typed() {
        return JSON.stringify(this.state.lines.map(({ key, text, name }) => [key, text, name]));
    }

    /** What was typed, for who leaves without saving. */
    get text() {
        const lines = this.state.lines.map(({ text, name }) => [text, name].filter(Boolean));
        const typed = lines.map((line) => line.join(" ")).filter(Boolean);
        return `${this.props.name}, ${this.props.title}: ${typed.join(", ")}`;
    }

    /** The hours of an entry. 0:20 of a third of an hour, or a correction below zero: what was not typed over goes
     * back as it came. */
    getValue(line) {
        const isSame = line.id && line.text === formatValue(line.value, this.props.unit);
        return isSame ? line.value : parseValue(line.text, this.props.unit);
    }

    get total() {
        const values = this.state.lines.map((line) => this.getValue(line) || 0);
        return formatValue(
            values.reduce((a, b) => a + b, 0),
            this.props.unit
        );
    }

    get canAdd() {
        return !this.props.readonly && this.props.canAdd && this.state.lines.at(-1)?.text;
    }

    add(onlyWhenAllLocked = false) {
        if (!onlyWhenAllLocked || this.state.lines.every((line) => line.locked)) {
            this.state.lines.push({ key: this.nextKey--, text: "", name: "", locked: false });
        }
    }

    remove(line) {
        this.state.lines = this.state.lines.filter((other) => other !== line);
    }

    onKeydown(ev) {
        if (ev.key === "Enter" && !ev.isComposing && !this.props.readonly) {
            ev.preventDefault();
            return this.confirm();
        }
    }

    async confirm() {
        if (this.isBusy) {
            return;
        }
        this.isBusy = true;
        const saving = this.save();
        const forget = () => (this.opened.saving = null);
        this.opened.saving = saving.then(forget, forget);
        try {
            await saving;
        } finally {
            this.isBusy = false;
        }
    }

    async save() {
        let wrong = false;
        const lines = [];
        for (const line of this.state.lines.filter((line) => !line.locked)) {
            const value = this.getValue(line);
            // An entry that already had 0 hours may keep its description.
            const isMissing = !value && Boolean(line.name.trim()) && line.value !== 0;
            line.wrong = wrongReason(isMissing ? null : value, this.props.unit, this.props.most);
            wrong = wrong || Boolean(line.wrong);
            lines.push({ id: line.id || false, value, name: line.name });
        }
        if (!wrong) {
            await this.props.onConfirm(lines);
            this.before = this.typed;
            this.props.close();
        }
    }
}

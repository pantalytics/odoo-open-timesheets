// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, useRef, useState } from "@odoo/owl";
import { formatValue, parseValue } from "../format";

/** One day of one line: a field to type in, or the total of what cannot be typed over. */
export class Cell extends Component {
    static template = "pan_timesheets.Cell";
    static props = {
        cell: { type: [Object, Boolean] },
        unit: String,
        label: String,
        locked: Boolean,
        failed: { type: [String, Boolean], optional: true },
        position: Array,
        onSave: Function,
        onOpen: Function,
        onMove: Function,
    };

    setup() {
        this.input = useRef("input");
        this.state = useState({ text: null, wrong: false });
    }

    get lines() {
        return this.props.cell ? this.props.cell.lines : [];
    }

    /** More than one entry, or one that is locked, is changed in the list. */
    get isInput() {
        return (
            !this.props.locked &&
            (!this.lines.length || (this.lines.length === 1 && !this.lines[0].locked))
        );
    }

    get stored() {
        const { cell, unit } = this.props;
        return cell && cell.value ? formatValue(cell.value, unit) : "";
    }

    get text() {
        return this.state.text ?? (this.props.failed || this.stored);
    }

    get names() {
        return this.lines
            .map((line) => line.name)
            .filter(Boolean)
            .join("\n");
    }

    get icon() {
        if (this.lines.some((line) => line.state === "time_off")) {
            return "fa-plane";
        }
        return this.props.locked || this.lines.some((line) => line.locked) ? "fa-lock" : "";
    }

    onFocus() {
        this.seen = this.props.cell && this.props.cell.seen;
        this.input.el.select();
    }

    onInput(ev) {
        this.state.text = ev.target.value;
        this.state.wrong = false;
    }

    /** Leaving the field saves it. What is no number stays there, in red. */
    commit() {
        if (this.state.text === null) {
            return;
        }
        const value = parseValue(this.state.text, this.props.unit);
        if (value === null) {
            this.state.wrong = true;
            return;
        }
        const text = this.state.text;
        this.state.text = null;
        const isSame = text === this.stored || value === (this.props.cell ? this.props.cell.value : 0);
        if (!isSame || this.props.failed) {
            this.props.onSave(value, this.seen, text);
        }
    }

    onKeydown(ev) {
        const { selectionStart, selectionEnd, value } = ev.target;
        const isAll = selectionStart === 0 && selectionEnd === value.length;
        const moves = {
            Enter: [ev.shiftKey ? -1 : 1, 0],
            ArrowUp: [-1, 0],
            ArrowDown: [1, 0],
            ArrowLeft: (isAll || selectionEnd === 0) && [0, -1],
            ArrowRight: (isAll || selectionStart === value.length) && [0, 1],
        };
        if (ev.key === "Escape") {
            ev.preventDefault();
            this.state.text = null;
            this.state.wrong = false;
        } else if (ev.altKey && ev.key === "ArrowDown") {
            ev.preventDefault();
            this.open();
        } else if (moves[ev.key]) {
            ev.preventDefault();
            this.commit();
            if (!this.state.wrong) {
                this.props.onMove(this.props.position, moves[ev.key]);
            }
        }
    }

    open() {
        this.commit();
        if (!this.state.wrong) {
            this.props.onOpen();
        }
    }
}

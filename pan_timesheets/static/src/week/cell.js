// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { formatValue } from "../format";

/** Why what was typed is not saved. */
export function draftReason(draft) {
    const { status, reason } = draft || {};
    return { wrong: reason, failed: _t("Not Saved") }[status] || "";
}

/** One day of one line: a field to type in, or the total of what cannot be typed over. */
export class Cell extends Component {
    static template = "pan_timesheets.Cell";
    static props = {
        cell: { type: [Object, Boolean] },
        unit: String,
        label: String,
        locked: Boolean,
        // What was typed and is not in the week yet: {text, status}, of which wrong and failed are not saved.
        draft: { type: [Object, Boolean], optional: true },
        position: Array,
        onSave: Function,
        onReset: Function,
        onOpen: Function,
        onMove: Function,
    };

    setup() {
        this.input = useRef("input");
        this.state = useState({ text: null });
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
        return this.state.text ?? (this.props.draft ? this.props.draft.text : this.stored);
    }

    get status() {
        return this.state.text === null && this.props.draft ? this.props.draft.status : "";
    }

    get title() {
        return this.state.text === null ? draftReason(this.props.draft) : "";
    }

    get names() {
        return this.lines
            .map((line) => line.name)
            .filter(Boolean)
            .join("\n");
    }

    /** What locks these hours: Approved, or Invoiced. */
    get lock() {
        return [...new Set(this.lines.map((line) => line.reason).filter(Boolean))].join(", ");
    }

    get hint() {
        return [this.lock, this.names].filter(Boolean).join("\n");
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
    }

    /** Leaving the field saves it, and tries again what was not saved. */
    commit() {
        const { draft } = this.props;
        const text = this.state.text ?? (this.status === "failed" ? draft.text : null);
        if (text !== null) {
            this.state.text = null;
            this.props.onSave(text, draft ? draft.seen : this.seen);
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
            if (this.state.text === null && !this.props.draft) {
                ev.target.blur(); // out of the field, to where the letters of the lines work
            }
            this.state.text = null;
            this.props.onReset();
        } else if (ev.altKey && ev.key === "ArrowDown") {
            ev.preventDefault();
            this.open();
        } else if (moves[ev.key]) {
            ev.preventDefault();
            this.commit();
            this.props.onMove(this.props.position, moves[ev.key]);
        }
    }

    open() {
        this.commit();
        this.props.onOpen();
    }
}

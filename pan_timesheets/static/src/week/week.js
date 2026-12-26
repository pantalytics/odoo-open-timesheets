// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, onMounted, onWillStart, useRef, useState } from "@odoo/owl";
import { deserializeDate } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { ConnectionLostError } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { Mutex } from "@web/core/utils/concurrency";
import { useBus, useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { formatPeriod, formatValue, sum } from "../format";
import { keepDay, takeStartDay } from "../start_day";
import { Cell } from "./cell";
import { CellDialog } from "./cell_dialog";
import { LineDialog } from "./line_dialog";

const MODEL = "pan.timesheet.week";

/** The key of a line of the week. */
export function rowKey(row) {
    return `${row.project.id}-${row.task ? row.task.id : 0}`;
}

/** The lines the user added, after those the server knows. */
export function withAdded(rows, added) {
    const known = new Set(rows.map(rowKey));
    return [...rows, ...added.filter((row) => !known.has(rowKey(row)))];
}

export class TimesheetWeek extends Component {
    static template = "pan_timesheets.Week";
    static components = { Cell, Layout };
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.timer = useService("pan_timer");
        this.root = useRef("root");
        this.timerState = useState(this.timer.state);
        this.state = useState({ week: null, added: [], failed: {}, day: false, isBusy: false });
        // One at a time, in the order they were typed: every answer is the week as it is after that.
        this.mutex = new Mutex();
        this.ownSeen = new Map();
        const context = this.props.action.context || {};
        this.employeeId = context.active_id || false;
        onWillStart(() => this.load(context.pan_day || takeStartDay()));
        onMounted(() => {
            keepDay(this.week.first);
            if (!this.week.is_own && this.week.employee) {
                this.env.config.setDisplayName(this.week.employee.name);
            }
        });
        useSetupAction({
            beforeLeave: () => this.mutex.getUnlockedDef(),
            beforeUnload: (ev) => this.onUnload(ev),
        });
        useBus(this.timer.bus, "STOPPED", () => this.reload());
    }

    // What is on the screen

    get week() {
        return this.state.week;
    }

    get rows() {
        return withAdded(this.week.rows, this.state.added);
    }

    get days() {
        return this.week.days.map((day) => {
            const date = deserializeDate(day.date);
            return {
                ...day,
                weekday: date.toFormat("ccc"),
                number: date.toFormat("d"),
                title: date.toFormat("cccc d MMMM"),
                isToday: day.date === this.week.today,
                total: sum(this.rows.map((row) => row.cells[day.date]?.value)),
            };
        });
    }

    get activeDay() {
        return this.days.find((day) => day.date === this.state.day);
    }

    get period() {
        return formatPeriod(this.week.first, this.week.last);
    }

    get total() {
        return sum(this.days.map((day) => day.total));
    }

    /** Hours of the contract, or null for who has none to compare with. */
    get expected() {
        const days = this.week.days.map((day) => day.expected);
        return days.includes(null) ? null : sum(days);
    }

    get canEdit() {
        return this.week.days.some((day) => !day.closed);
    }

    get canReopen() {
        return this.week.can_approve && this.week.state !== "open";
    }

    get approved() {
        const [approval] = this.week.approvals;
        if (!approval) {
            return "";
        }
        const day = deserializeDate(approval.on.slice(0, 10)).toFormat("d MMMM yyyy");
        return _t("%(name)s, %(day)s", { name: approval.name, day });
    }

    rowKey(row) {
        return rowKey(row);
    }

    rowTotal(row) {
        return sum(Object.values(row.cells).map((cell) => cell.value));
    }

    format(value) {
        return formatValue(value, this.week.unit);
    }

    label(row, day) {
        return [row.project.name, row.task && row.task.name, day.title].filter(Boolean).join(", ");
    }

    failedKey(row, date) {
        return `${rowKey(row)}/${date}`;
    }

    isTiming(row) {
        const { project, task } = this.timerState.timer || {};
        return Boolean(project) && rowKey(row) === rowKey({ project, task });
    }

    // Loading

    show(week) {
        if (!this.week || week.first !== this.week.first) {
            this.state.added = [];
            this.state.failed = {};
            const isNow = week.first <= week.today && week.today <= week.last;
            this.state.day = isNow ? week.today : week.first;
            this.ownSeen.clear();
        }
        this.state.week = week;
        keepDay(week.first);
    }

    async load(day) {
        this.show(await this.orm.call(MODEL, "get_week", [this.employeeId, day || false]));
    }

    reload() {
        return this.mutex.exec(() => this.load(this.week.first));
    }

    goTo(day) {
        return this.mutex.exec(() => this.load(day));
    }

    onUnload(ev) {
        this.root.el?.querySelector("input:focus")?.blur();
        if (this.mutex._unlockedProm || Object.keys(this.state.failed).length) {
            ev.preventDefault();
            ev.returnValue = "Unsaved";
        }
    }

    // Changing

    saveCell(row, date, value, seen, text) {
        return this.save(row, date, seen, text, (cell) => {
            const [line] = cell ? cell.lines : [];
            return [{ id: line ? line.id : false, value, name: line ? line.name : "" }];
        });
    }

    /** Write a cell as it was seen. A save of our own in the mean time is no change of somebody else. */
    save(row, date, seen, text, getLines) {
        const key = this.failedKey(row, date);
        return this.mutex.exec(async () => {
            let known = seen || this.week.empty;
            while (this.ownSeen.has(key + known)) {
                known = this.ownSeen.get(key + known);
            }
            const find = (rows) => rows.find((other) => rowKey(other) === rowKey(row));
            const cell = find(this.rows)?.cells[date];
            const args = [
                this.week.employee.id,
                row.project.id,
                row.task ? row.task.id : false,
                date,
                known,
                getLines(cell),
            ];
            let result;
            try {
                result = await this.orm.call(MODEL, "save_cell", args);
            } catch (error) {
                if (error instanceof ConnectionLostError) {
                    // Keep what was typed: leaving the field again tries once more.
                    this.state.failed[key] = text || "";
                } else {
                    await this.load(this.week.first);
                }
                throw error;
            }
            delete this.state.failed[key];
            if (!find(result.week.rows) && !find(this.state.added)) {
                this.state.added.push({ ...row, cells: {} });
            }
            if (result.changed) {
                this.notifyChanged();
            } else {
                const after = find(result.week.rows)?.cells[date]?.seen || result.week.empty;
                if (after !== known) {
                    this.ownSeen.set(key + known, after);
                }
            }
            this.show(result.week);
        });
    }

    notifyChanged() {
        this.notification.add(_t("These hours were changed elsewhere. This is how they are now."), {
            type: "warning",
        });
    }

    async openCell(row, day) {
        await this.mutex.getUnlockedDef();
        const cell = this.rows.find((other) => rowKey(other) === rowKey(row))?.cells[day.date];
        this.dialog.add(CellDialog, {
            title: this.label(row, day),
            unit: this.week.unit,
            lines: cell ? cell.lines : [],
            readonly: day.closed,
            onConfirm: (lines) => this.save(row, day.date, cell && cell.seen, "", () => lines),
        });
    }

    addLine() {
        this.dialog.add(LineDialog, {
            onConfirm: (row) => {
                this.state.added.push(row);
                const index = this.rows.findIndex((other) => rowKey(other) === rowKey(row));
                const today = this.week.days.findIndex((day) => day.date === this.week.today);
                setTimeout(() => this.focus(index, this.env.isSmall ? 0 : Math.max(today, 0)), 50);
            },
        });
    }

    focus(row, column) {
        const cell = this.root.el?.querySelector(`[data-row="${row}"][data-column="${column}"]`);
        cell?.focus();
        return Boolean(cell);
    }

    /** To the next field in that direction: past what is locked. */
    move([row, column], [down, right]) {
        const columns = this.env.isSmall ? 1 : this.week.days.length;
        do {
            row += down;
            column += right;
        } while (
            row >= 0 &&
            column >= 0 &&
            row < this.rows.length &&
            column < columns &&
            !this.focus(row, column)
        );
    }

    /** One click at a time, after everything that was typed. */
    async run(action) {
        if (this.state.isBusy) {
            return;
        }
        this.state.isBusy = true;
        try {
            await this.mutex.exec(action);
        } finally {
            this.state.isBusy = false;
        }
    }

    copyLastWeek() {
        return this.run(async () => {
            const args = [this.week.employee.id, this.week.first];
            const { copied, week } = await this.orm.call(MODEL, "copy_last_week", args);
            this.show(week);
            if (!copied) {
                this.notification.add(_t("There was nothing to copy."), { type: "info" });
            }
        });
    }

    approve() {
        return this.run(async () => {
            const people = [{ id: this.week.employee.id, seen: this.week.seen }];
            const { changed } = await this.orm.call(MODEL, "approve_week", [
                this.week.first,
                people,
            ]);
            if (changed.length) {
                this.notifyChanged();
            }
            await this.load(this.week.first);
        });
    }

    reopen() {
        return this.run(async () => {
            await this.orm.call(MODEL, "reopen_week", [this.week.first, this.week.employee.id]);
            await this.load(this.week.first);
        });
    }

    toggleTimer(row) {
        return this.isTiming(row)
            ? this.timer.stop()
            : this.timer.start(row.project.id, row.task && row.task.id);
    }
}

registry.category("actions").add("pan_timesheets.week", TimesheetWeek);

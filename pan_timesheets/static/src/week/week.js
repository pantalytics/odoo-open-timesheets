// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import {
    Component,
    onMounted,
    onWillStart,
    onWillUnmount,
    status,
    useRef,
    useState,
} from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { deserializeDate } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { ConnectionLostError } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { Mutex } from "@web/core/utils/concurrency";
import { useBus, useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { formatPlace, formatValue, parseValue, sum, wrongReason } from "../format";
import { ViewScaleSelector } from "@web/views/view_components/view_scale_selector";
import {
    formatScale,
    getScales,
    periodTitles,
    rememberedScale,
    rememberScale,
} from "../scale";
import { keepStart, takeStart } from "../start_day";
import { Cell, draftReason } from "./cell";
import { CellDialog } from "./cell_dialog";
import { LineDialog } from "./line_dialog";
import { NotSavedDialog } from "./not_saved_dialog";
import { useRowKeys } from "./week_keys";

const MODEL = "pan.timesheet.week";
const RETRY_AFTER = 5000;
const UNDO_FOR = 10000;

/** The key of a line of the week. */
export function rowKey(row) {
    return `${row.project.id}-${row.task ? row.task.id : 0}`;
}

/** The lines as the server has them now, in the place they have on the screen. New ones come after them, but nothing
 * more is suggested to somebody who types. */
export function keepRows(shown, rows) {
    const byKey = new Map(rows.map((row) => [rowKey(row), row]));
    const known = new Set(shown.map(rowKey));
    return [
        ...shown.map((row) => byKey.get(rowKey(row)) || { ...row, cells: {} }),
        ...rows.filter((row) => !row.suggested && !known.has(rowKey(row))),
    ];
}

export class TimesheetWeek extends Component {
    static template = "pan_timesheets.Week";
    static components = { Cell, Layout, ViewScaleSelector };
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.timer = useService("pan_timer");
        this.root = useRef("root");
        this.timerState = useState(this.timer.state);
        this.state = useState({ week: null, rows: [], drafts: {}, day: false, isBusy: false });
        // One at a time, in the order they were typed: every answer is the week as it is after that.
        this.mutex = new Mutex();
        this.ownSeen = new Map();
        this.lastDraft = 0;
        this.keys = useRowKeys(this);
        this.closeUndo = () => {};
        this.closeChanged = () => {};
        // The dialog with the entries of a cell, as long as it is open.
        this.entries = null;
        const context = this.props.action.context || {};
        this.employeeId = context.active_id || false;
        // A day that somebody chose is the one to look at, on a phone too.
        const { day, scale } = takeStart();
        const start = day || context.pan_day || context.pan_week;
        this.scales = getScales("day", "week", "month");
        // A mail, the timer and Approve are about a week, whatever was chosen here.
        const usual = start ? "week" : rememberedScale("week", this.scales);
        onWillStart(() =>
            this.load(start, !day && context.pan_day, scale || context.pan_scale || usual)
        );
        onMounted(() => {
            // From the bottom of a long list to the top of a week.
            for (let el = this.root.el; el; el = el.parentElement) {
                el.scrollTop = 0;
            }
            keepStart({ day: this.week.first, scale: this.scale });
            if (!this.week.is_own && this.week.employee) {
                this.env.config.setDisplayName(this.week.employee.name);
            }
        });
        useSetupAction({
            beforeLeave: () => this.mayLeave(),
            beforeUnload: (ev) => this.onUnload(ev),
        });
        useBus(this.timer.bus, "STOPPED", () => this.reload());
        const retry = () => !this.mutex._unlockedProm && this.retry();
        const interval = browser.setInterval(retry, RETRY_AFTER);
        browser.addEventListener("online", retry);
        onWillUnmount(() => {
            browser.clearInterval(interval);
            browser.removeEventListener("online", retry);
            this.closeUndo();
            this.closeChanged();
        });
    }

    // What is on the screen

    get week() {
        return this.state.week;
    }

    get rows() {
        return this.state.rows;
    }

    get scale() {
        return this.week.scale || "week";
    }

    get navigation() {
        return { ...this.week, ...periodTitles(this.scale) };
    }

    /** The first days of the week that belong to the month before. */
    get blanks() {
        return Array.from({ length: this.week.offset || 0 }, (_, index) => index);
    }

    get days() {
        return this.week.days.map((day) => {
            const { title, weekday, number } = this.dayNames.get(day.date);
            const isUnsaved = Object.values(this.state.drafts).some(
                (draft) => draft.date === day.date && draftReason(draft)
            );
            return {
                ...day,
                weekday,
                number,
                title,
                label: isUnsaved ? `${title}, ${_t("Not Saved")}` : title,
                isToday: day.date === this.week.today,
                total: sum(this.rows.map((row) => row.cells[day.date]?.value)),
                isUnsaved,
            };
        });
    }

    get activeDay() {
        return this.days.find((day) => day.date === this.state.day);
    }

    get period() {
        return formatScale(this.scale, this.week.first, this.week.last);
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
        return this.week.can_reopen;
    }

    /** A timer that starts on an approved day could not be stopped. */
    get canStart() {
        const today = this.week.days.find((day) => day.date === this.week.today);
        return this.week.is_own && Boolean(today) && !today.closed;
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

    cellKey(row, date) {
        return `${rowKey(row)}/${date}`;
    }

    reason(row, date) {
        return draftReason(this.state.drafts[this.cellKey(row, date)]);
    }

    /** What is not saved on this line and why: all of it, or on a phone that of the day it shows. */
    reasons(row) {
        if (!Object.keys(this.state.drafts).length) {
            return [];
        }
        const days = this.env.isSmall ? [this.activeDay] : this.days;
        return days
            .map((day) => ({ date: day.date, day, text: this.reason(row, day.date) }))
            .filter(({ text }) => text)
            .map(({ date, day, text }) => ({
                date,
                text: this.env.isSmall ? text : `${day.weekday} ${day.number}: ${text}`,
            }));
    }

    /** Why a line is there that nobody asked for. */
    suggestion({ suggested }) {
        if (!suggested) {
            return "";
        }
        if (suggested.reason === "deadline") {
            const day = deserializeDate(suggested.date).toFormat("d MMMM");
            return _t("Suggested, deadline %s", day);
        }
        return suggested.reason === "planned" ? _t("Suggested, planned") : _t("Suggested, recent");
    }

    /** What is left of the allocated time of the task, or how much it is over. */
    allocated({ allocated }) {
        if (!allocated) {
            return false;
        }
        const { value, spent } = allocated;
        const left = this.format(value - spent);
        const isOver = left.startsWith("-");
        const hours = { allocated: this.format(value), spent: this.format(spent) };
        return {
            isOver,
            text: isOver
                ? _t("%(over)s over the allocated %(allocated)s", { ...hours, over: left.slice(1) })
                : _t("%(left)s left of %(allocated)s", { ...hours, left }),
            title: _t("Allocated %(allocated)s, spent %(spent)s", hours),
        };
    }

    getCell(row, date) {
        return this.rows.find((other) => rowKey(other) === rowKey(row))?.cells[date];
    }

    isTiming(row) {
        const { project, task } = this.timerState.timer || {};
        return Boolean(project) && rowKey(row) === rowKey({ project, task });
    }

    // Loading

    show(week, day) {
        const isOther =
            !this.week || week.first !== this.week.first || week.scale !== this.week.scale;
        this.state.rows = isOther ? week.rows || [] : keepRows(this.rows, week.rows);
        if (isOther) {
            this.closeUndo();
            this.state.drafts = {};
            const isNow = week.first <= week.today && week.today <= week.last;
            this.state.day = isNow ? week.today : week.first;
            this.ownSeen.clear();
            // Once, as a month has many cells.
            this.dayNames = new Map(
                (week.days || []).map(({ date }) => {
                    const day = deserializeDate(date);
                    const names = {
                        title: day.toFormat("cccc d MMMM"),
                        weekday: day.toFormat("ccc"),
                        number: day.toFormat("d"),
                    };
                    return [date, names];
                })
            );
        }
        if (day) {
            this.state.day = day;
        }
        this.state.week = week;
        if (status(this) === "mounted") {
            // Before that the address is still that of the screen this one comes from.
            keepStart({ day: week.first, scale: this.scale });
        }
    }

    async load(day, active, scale = this.scale) {
        const args = [this.employeeId, day || false, scale];
        const week = await this.orm.call(MODEL, "get_week", args);
        this.show(week, active);
    }

    reload() {
        return this.mutex.exec(() => this.load(this.week.first));
    }

    /** "previous", "today" or "next", of what is there by then: a fast second click counts. */
    async goTo(step) {
        const { first, last, today } = this.week;
        const isHere = step === "today" && first <= today && today <= last;
        if (isHere || (await this.mayLeave())) {
            await this.mutex.exec(() => this.load(this.week[step]));
        }
    }

    /** Around the day that is on the screen: today, or on a phone the chosen one. */
    async setScale(scale) {
        if (scale !== this.scale && (await this.mayLeave())) {
            rememberScale("week", scale);
            const { day } = this.state;
            await this.mutex.exec(() => this.load(day, day, scale));
        }
    }

    onUnload(ev) {
        this.root.el?.querySelector("input:focus")?.blur();
        const isTyped = Object.keys(this.state.drafts).length || this.entries?.isChanged();
        if (this.mutex._unlockedProm || isTyped) {
            ev.preventDefault();
            ev.returnValue = "Unsaved";
        }
    }

    // Changing

    /** Save what was typed in a cell. What is no number of hours, or gets no answer, stays there as it was typed. */
    saveCell(row, date, text, seen) {
        const key = this.cellKey(row, date);
        const draft = { id: ++this.lastDraft, row, date, text, seen, status: "saving" };
        draft.value = parseValue(text, this.week.unit);
        const reason = wrongReason(draft.value, this.week.unit, this.week.most);
        if (reason) {
            this.state.drafts[key] = { ...draft, status: "wrong", reason };
            return;
        }
        const cell = this.getCell(row, date);
        const [value, before] = [cell ? cell.value : 0, this.state.drafts[key]];
        const isSame = draft.value === value || (value && text === this.format(value));
        if (isSame && !this.mutex._unlockedProm && (!before || before.status === "wrong")) {
            delete this.state.drafts[key];
            return;
        }
        this.state.drafts[key] = draft;
        return this.saveDraft(draft);
    }

    saveDraft({ id, row, date, seen, value }) {
        const getLines = (cell) => {
            const [line] = cell ? cell.lines : [];
            return [{ id: line ? line.id : false, value, name: line ? line.name : "" }];
        };
        return this.save(row, date, seen, getLines, id);
    }

    /** Forget what was typed in a cell, unless it is on its way to the server. */
    resetCell(row, date) {
        const key = this.cellKey(row, date);
        if (this.state.drafts[key] && this.state.drafts[key].status !== "saving") {
            delete this.state.drafts[key];
        }
    }

    /** Send again what got no answer. */
    async retry() {
        const drafts = Object.values(this.state.drafts);
        for (const draft of drafts.filter(({ status }) => status === "failed")) {
            draft.status = "saving";
            try {
                await this.saveDraft(draft);
            } catch (error) {
                if (!(error instanceof ConnectionLostError)) {
                    throw error;
                }
                return;
            }
        }
    }

    /** Write a cell as it was seen. A save of our own in the mean time is no change of somebody else. */
    save(row, date, seen, getLines, draftId) {
        const key = this.cellKey(row, date);
        const setDraft = (status) => {
            // Somebody who typed on has a newer one.
            if (draftId && this.state.drafts[key]?.id === draftId) {
                if (status) {
                    this.state.drafts[key].status = status;
                } else {
                    delete this.state.drafts[key];
                }
            }
        };
        return this.mutex.exec(async () => {
            let known = seen || this.week.empty;
            while (this.ownSeen.has(key + known)) {
                known = this.ownSeen.get(key + known);
            }
            const lines = getLines(this.getCell(row, date));
            const args = [
                this.week.employee.id,
                row.project.id,
                row.task ? row.task.id : false,
                date,
                known,
                lines,
                this.scale,
            ];
            let result;
            try {
                result = await this.orm.call(MODEL, "save_cell", args);
            } catch (error) {
                if (error instanceof ConnectionLostError) {
                    setDraft("failed");
                } else {
                    await this.load(this.week.first);
                    setDraft(false);
                    if (this.isClosed(date)) {
                        this.notifyChanged(row, date);
                        return;
                    }
                }
                throw error;
            }
            setDraft(false);
            this.show(result.week);
            const after = this.getCell(row, date);
            if (!result.changed) {
                const now = after?.seen || this.week.empty;
                if (now !== known) {
                    this.ownSeen.set(key + known, now);
                    // What was there before may come back: that is the newest again, and leads nowhere.
                    this.ownSeen.delete(key + now);
                }
            } else if ((after ? after.value : 0) !== sum(lines.map((line) => line.value))) {
                // The same hours are ours: they were saved, and only the answer got lost.
                this.notifyChanged(row, date);
            }
        });
    }

    isClosed(date) {
        return this.week.days.some((day) => day.date === date && day.closed);
    }

    /** Whether the week may go: all of it is saved, or the user does not need the rest. */
    async mayLeave() {
        this.root.el?.querySelector("input:focus")?.blur();
        await this.mutex.getUnlockedDef();
        await this.retry();
        await this.entries?.saving;
        const drafts = Object.values(this.state.drafts);
        const isTyping = Boolean(this.entries?.isChanged());
        if (!drafts.length && !isTyping) {
            return true;
        }
        const names = drafts.map(({ row, date, text }) => {
            const day = this.days.find((day) => day.date === date);
            return `${this.label(row, day)}: ${text}`;
        });
        if (isTyping) {
            names.push(this.entries.getText());
        }
        return new Promise((resolve) => {
            this.dialog.add(
                NotSavedDialog,
                {
                    title: _t("Not Saved"),
                    body: names.join("\n"),
                    confirmLabel: _t("Discard"),
                    confirmClass: "btn-danger",
                    confirm: () => {
                        this.entries?.close();
                        resolve(true);
                    },
                    cancelLabel: _t("Stay"),
                    cancel: () => resolve(false),
                },
                { onClose: () => resolve(false) }
            );
        });
    }

    /** Once, also when more cells of somebody who types fast are refused. */
    notifyChanged(row, date) {
        const lines = (row && this.getCell(row, date)?.lines) || [];
        const isApproved =
            this.isClosed(date) || lines.some((line) => line.state === "approved");
        const text = isApproved
            ? _t("These hours are approved now, and were not changed.")
            : _t("These hours were changed elsewhere. This is how they are now.");
        this.closeChanged();
        this.closeChanged = this.notification.add(text, { type: "warning" });
    }

    async openCell(row, day) {
        await this.mutex.getUnlockedDef();
        if (this.state.drafts[this.cellKey(row, day.date)]) {
            // What was typed there is not saved, and says why: first that.
            const index = this.rows.findIndex((other) => rowKey(other) === rowKey(row));
            this.focus(index, this.env.isSmall ? 0 : this.days.findIndex((d) => d.date === day.date));
            return;
        }
        const cell = this.getCell(row, day.date);
        this.dialog.add(
            CellDialog,
            {
                title: day.title,
                name: formatPlace(row),
                unit: this.week.unit,
                most: this.week.most,
                lines: cell ? cell.lines : [],
                readonly: day.closed,
                canAdd: !row.locked,
                onConfirm: (lines) => this.save(row, day.date, cell && cell.seen, () => lines),
                onOpened: (entries) => (this.entries = entries),
            },
            { onClose: () => (this.entries = null) }
        );
    }

    addLine() {
        this.dialog.add(LineDialog, {
            onConfirm: (row) => {
                if (!this.rows.some((other) => rowKey(other) === rowKey(row))) {
                    this.state.rows.push(row);
                }
                const index = this.rows.findIndex((other) => rowKey(other) === rowKey(row));
                const column = this.env.isSmall ? 0 : this.getStartColumn();
                setTimeout(() => this.focus(index, column), 50);
            },
        });
    }

    /** Today, or the first day somebody works. */
    getStartColumn() {
        const { days, today } = this.week;
        const open = days.filter((day) => !day.closed);
        const start =
            open.find((day) => day.date === today) || open.find((day) => day.expected) || open[0];
        return days.indexOf(start);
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
            const result = await this.orm.call(MODEL, "copy_last_week", args);
            const { copied, undo, week } = result;
            this.show(week);
            const text = this.getCopied(result);
            if (!copied) {
                this.notification.add(text, { type: "info" });
                return;
            }
            this.closeUndo();
            this.closeUndo = this.notification.add(text, {
                type: "success",
                autocloseDelay: UNDO_FOR,
                buttons: [
                    { name: _t("Undo"), onClick: () => this.undoCopy([...args, undo]) },
                ],
            });
        });
    }

    getCopied({ copied, skipped = {} }) {
        const reasons = {
            no_working_day: (count) => _t("Not copied, no working day: %s", count),
            taken: (count) => _t("Not copied, the day has hours: %s", count),
            approved: (count) => _t("Not copied, the day is approved: %s", count),
            not_in_use: (count) => _t("Not copied, project or task not in use: %s", count),
        };
        const left = Object.entries(skipped).map(([reason, count]) => reasons[reason](count));
        if (!copied && !left.length) {
            return _t("There was nothing to copy.");
        }
        return [_t("Entries copied: %s", copied), ...left].join(". ");
    }

    undoCopy(args) {
        this.closeUndo();
        return this.run(async () => {
            const { kept, week } = await this.orm.call(MODEL, "undo_copy", args);
            this.show(week);
            if (kept) {
                this.notification.add(_t("Entries kept, they were changed: %s", kept), {
                    type: "info",
                });
            }
        });
    }

    async approve() {
        if (!(await this.mayLeave())) {
            return;
        }
        this.state.drafts = {};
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
            const args = [this.week.first, this.week.employee.id];
            const { opened, kept } = await this.orm.call(MODEL, "reopen_week", args);
            await this.load(this.week.first);
            if (kept) {
                this.notification.add(
                    opened
                        ? _t("Entries that are invoiced and stay approved: %s", kept)
                        : _t("These hours are invoiced and stay approved."),
                    { type: "info" }
                );
            }
        });
    }

    toggleTimer(row, ev) {
        if (ev.detail > 1) {
            return; // the second click of a double one
        }
        return this.isTiming(row)
            ? this.timer.stop()
            : this.timer.start(row.project.id, row.task && row.task.id);
    }
}

registry.category("actions").add("pan_timesheets.week", TimesheetWeek);

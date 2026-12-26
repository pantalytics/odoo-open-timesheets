// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, onMounted, onWillStart, onWillUnmount, useState } from "@odoo/owl";
import { CheckBox } from "@web/core/checkbox/checkbox";
import { serializeDate, deserializeDate } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { formatPeriod, formatValue } from "../format";
import { keepDay, takeStartDay } from "../start_day";

const MODEL = "pan.timesheet.week";

/** The week of everybody this user approves. */
export class TimesheetTeam extends Component {
    static template = "pan_timesheets.Team";
    static components = { CheckBox, Layout };
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        // Back from the week of somebody, the list is as it was left.
        const { day, filter = "all" } = this.props.state || {};
        this.state = useState({ team: null, selected: {}, filter, search: "", isBusy: false });
        useSetupAction({
            getLocalState: () => ({ day: this.state.team.first, filter: this.state.filter }),
        });
        onWillStart(() => this.load(day || takeStartDay()));
        this.closeChanged = () => {};
        onWillUnmount(() => this.closeChanged());
        onMounted(() => keepDay(this.state.team.first));
    }

    get period() {
        return formatPeriod(this.state.team.first, this.state.team.last);
    }

    get navigation() {
        const move = (day, days) => serializeDate(deserializeDate(day).plus({ days }));
        const { first, last, today } = this.state.team;
        return { previous: move(first, -1), next: move(last, 1), today };
    }

    get waiting() {
        return this.state.team.people.filter((person) => person.waiting);
    }

    get withoutApprover() {
        return this.state.team.people.filter((person) => !person.has_approver);
    }

    get missing() {
        return this.state.team.people.filter((person) => person.missing);
    }

    /** The days of somebody, when the weeks of their company are not those of the screen. */
    otherWeek({ first, last }) {
        return first === this.state.team.first ? "" : formatPeriod(first, last);
    }

    get people() {
        const text = this.state.search.trim().toLowerCase();
        const filters = {
            waiting: this.waiting,
            missing: this.missing,
            no_approver: this.withoutApprover,
        };
        const people = filters[this.state.filter] || this.state.team.people;
        return people.filter((person) => person.name.toLowerCase().includes(text));
    }

    /** Who Approve is for: the selected, and only those on the screen. */
    get chosen() {
        return this.people.filter((person) => person.waiting && this.state.selected[person.id]);
    }

    get isAllSelected() {
        const waiting = this.people.filter((person) => person.waiting);
        return Boolean(waiting.length) && waiting.length === this.chosen.length;
    }

    format(value, person) {
        return formatValue(value, person.unit);
    }

    select(person, isSelected) {
        this.state.selected[person.id] = isSelected;
    }

    selectAll(isSelected) {
        this.state.selected = Object.fromEntries(
            this.people.map((person) => [person.id, isSelected && person.waiting])
        );
    }

    async load(day) {
        const team = await this.orm.call(MODEL, "get_team", [day || false]);
        if (!this.state.team || this.state.team.first !== team.first) {
            this.state.selected = {};
        }
        this.state.team = team;
        keepDay(team.first);
    }

    goTo(day) {
        this.closeChanged();
        return this.load(day);
    }

    difference(person) {
        return this.format(person.value - person.expected, person);
    }

    /** The week, or among those without an approver the employee, to choose one. */
    open(person) {
        if (this.state.filter === "no_approver" && this.state.team.can_open_employee) {
            return this.action.doAction({
                type: "ir.actions.act_window",
                res_model: "hr.employee",
                res_id: person.id,
                views: [[false, "form"]],
            });
        }
        return this.action.doAction("pan_timesheets.action_week", {
            additionalContext: { active_id: person.id, pan_day: person.first },
        });
    }

    async approve(people) {
        if (this.state.isBusy) {
            return;
        }
        this.state.isBusy = true;
        this.closeChanged();
        const { period } = this;
        const { first } = this.state.team;
        try {
            const seen = people.map(({ id, seen, first }) => ({ id, seen, first }));
            const { changed } = await this.orm.call(MODEL, "approve_week", [first, seen]);
            this.state.selected = {};
            if (changed.length) {
                this.closeChanged = this.notification.add(
                    _t("%(week)s: not approved, the hours were changed: %(names)s", {
                        week: period,
                        names: changed.join(", "),
                    }),
                    { type: "warning", sticky: true }
                );
            }
        } finally {
            // Busy until the new state is there: approving the old one again would only be refused.
            await this.load(first).finally(() => (this.state.isBusy = false));
        }
    }
}

registry.category("actions").add("pan_timesheets.team", TimesheetTeam);

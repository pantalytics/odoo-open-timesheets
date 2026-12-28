// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, onWillStart, useEffect, useState } from "@odoo/owl";
import { deserializeDate } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { KeepLast, Mutex } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { Layout } from "@web/search/layout";
import { ViewScaleSelector } from "@web/views/view_components/view_scale_selector";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { formatPlace, formatValue, sum } from "../format";
import {
    formatScale,
    getScales,
    periodTitles,
    rememberedScale,
    rememberScale,
} from "../scale";
import { keepStart, takeStart } from "../start_day";

const HOURS = { name: "hours", factor: 1 };

function addCells(target, cells) {
    for (const [date, hours] of Object.entries(cells)) {
        target[date] = (target[date] || 0) + hours;
    }
    return target;
}

/** One line per employee, with where their hours are below it. */
export function groupByEmployee(people) {
    return people.map((person) => ({
        key: `employee-${person.id}`,
        name: person.name,
        person,
        unit: person.unit,
        cells: person.rows.reduce((cells, row) => addCells(cells, row.cells), {}),
        expected: person.expected,
        children: person.rows.map((row) => ({
            key: `${row.project.id}-${row.task ? row.task.id : 0}`,
            name: formatPlace(row),
            person,
            cells: row.cells,
        })),
    }));
}

/** One line per project, with who worked on it below it. */
export function groupByProject(people, unit) {
    const projects = new Map();
    for (const person of people) {
        for (const { project, cells } of person.rows) {
            if (!projects.has(project.id)) {
                projects.set(project.id, {
                    key: `project-${project.id}`,
                    name: project.name,
                    unit,
                    cells: {},
                    children: new Map(),
                });
            }
            const group = projects.get(project.id);
            addCells(group.cells, cells);
            if (!group.children.has(person.id)) {
                const child = { key: String(person.id), name: person.name, person, cells: {} };
                group.children.set(person.id, child);
            }
            addCells(group.children.get(person.id).cells, cells);
        }
    }
    return [...projects.values()]
        .map((group) => ({ ...group, children: [...group.children.values()] }))
        .sort((a, b) => a.name.localeCompare(b.name));
}

/** The hours of everybody this user approves, by day. They are changed in the week of the person. */
export class TimesheetTeamGrid extends Component {
    static template = "pan_timesheets.TeamGrid";
    static components = { Layout, ViewScaleSelector };
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.keepLast = new KeepLast();
        this.steps = new Mutex();
        this.scales = getScales("week", "month");
        const { day, scale, search, filter, open } = this.props.state || takeStart();
        this.state = useState({
            grid: null,
            search,
            isByProject: filter === "project",
            open: open || {},
        });
        useSetupAction({ getLocalState: () => ({ ...this.view, open: { ...this.state.open } }) });
        const usual = day ? "week" : rememberedScale("team", this.scales);
        onWillStart(() => this.load(day, scale || usual));
        useEffect(
            () => keepStart(this.view),
            () => Object.values(this.view)
        );
    }

    /** What the screen shows: Back and a reload give the same. */
    get view() {
        const { grid, search, isByProject } = this.state;
        return {
            day: grid.first,
            scale: grid.scale,
            search,
            filter: isByProject ? "project" : "",
        };
    }

    get period() {
        const { scale, first, last } = this.state.grid;
        return formatScale(scale, first, last);
    }

    get navigation() {
        return { ...this.state.grid, ...periodTitles(this.state.grid.scale) };
    }

    get days() {
        const { days, today } = this.state.grid;
        return days.map((day) => {
            const date = deserializeDate(day);
            return {
                date: day,
                weekday: date.toFormat("ccc"),
                number: date.toFormat("d"),
                isToday: day === today,
                isWeekend: date.weekday > 5,
            };
        });
    }

    /** For what is added up over people: hours when their companies do not write the same. */
    get unit() {
        const units = new Map(this.state.grid.people.map(({ unit }) => [unit.name, unit]));
        return units.size === 1 ? [...units.values()][0] : HOURS;
    }

    get groups() {
        const { grid, isByProject, search } = this.state;
        const text = search.trim().toLowerCase();
        const groups = isByProject
            ? groupByProject(grid.people, this.unit)
            : groupByEmployee(grid.people);
        return groups.filter(({ name }) => name.toLowerCase().includes(text));
    }

    /** The groups on the screen together. */
    addUp(groups) {
        return groups.reduce((cells, group) => addCells(cells, group.cells), {});
    }

    format(hours, unit) {
        return formatValue(hours * unit.factor, unit.name);
    }

    total(cells) {
        return sum(Object.values(cells));
    }

    /** What the contract asks, or null for who has none to compare with. */
    contract({ expected }) {
        return expected ? this.total(expected) : null;
    }

    isShort({ person, expected, cells }, date) {
        return Boolean(
            expected &&
                date <= this.state.grid.today &&
                !person.closed.includes(date) &&
                (expected[date] || 0) - (cells[date] || 0) > 0.01
        );
    }

    /** The hours of a day. Nothing is 0:00 only where the contract asked for hours. */
    cell(group, date) {
        const hours = group.cells[date];
        return hours !== undefined || this.isShort(group, date)
            ? this.format(hours || 0, group.unit)
            : "";
    }

    load(day, scale = this.state.grid.scale) {
        return this.keepLast
            .add(this.orm.call("pan.timesheet.week", "get_team_grid", [day || false, scale]))
            .then((grid) => {
                this.state.grid = grid;
            });
    }

    /** "previous", "today" or "next", of what is there by then: a fast second click counts. */
    goTo(step) {
        return this.steps.exec(() => this.load(this.navigation[step]));
    }

    setScale(scale) {
        rememberScale("team", scale);
        const { first, last, today } = this.state.grid;
        return this.load(first <= today && today <= last ? today : first, scale);
    }

    toggle({ key }) {
        this.state.open[key] = !this.state.open[key];
    }

    /** The hours of somebody, there to approve and correct: this period, or the week of a day. */
    open({ person }, date) {
        const { first, scale } = this.state.grid;
        return this.action.doAction("pan_timesheets.action_week", {
            additionalContext: {
                active_id: person.id,
                ...(date ? { pan_day: date } : { pan_week: first, pan_scale: scale }),
            },
        });
    }
}

registry.category("actions").add("pan_timesheets.team_grid", TimesheetTeamGrid);

# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

from ..tools import days_between, fingerprint, period_of, week_of
from .reminder import USER

MAX_HOURS = 24


class TimesheetWeek(models.AbstractModel):
    """The week of one employee, as the screen shows and fills it. Every value goes over the line in the unit the
    company chose: hours or days."""

    _name = "pan.timesheet.week"
    _description = "Timesheet Week"

    # What the screen calls

    @api.model
    def get_week(self, employee_id=False, day=False, scale="week"):
        """The hours of the week with this day in it, or of the day or month."""
        employee = self._get_employee(employee_id)
        company = employee.company_id or self.env.company
        first, last = period_of(company, day, scale)
        before = first - timedelta(days=1)
        week = {
            "scale": scale if scale in ("day", "month") else "week",
            "first": str(first),
            "last": str(last),
            "today": str(fields.Date.context_today(self)),
            # Where in its week the first day is.
            "offset": (first - week_of(company, first)[0]).days,
            "previous": str(period_of(company, before, scale)[0]),
            "next": str(last + timedelta(days=1)),
            "employee": False,
        }
        if not employee:
            return week
        lines = self._search_lines(employee, first, last)
        approvals = self.env["pan.timesheet.approval"]._search_closed(
            employee, first, last
        )
        closed = self.env["pan.timesheet.approval"]._get_closed_days(
            employee, first, last
        )[employee.id]
        unit = employee.company_id._pan_unit()
        contract = self._get_contract(employee, first, last, lines)[employee.id]
        days = days_between(first, last)
        is_own = employee.user_id == self.env.user
        can_approve = bool(employee._pan_get_approvable())
        approved = lines.filtered(lambda line: line.pan_approval_state == "approved")
        return {
            **week,
            "employee": {"id": employee.id, "name": employee.name},
            "is_own": is_own,
            "most": MAX_HOURS * unit["factor"],
            "unit": unit["name"],
            "step": (employee.company_id.pan_timer_rounding or 15)
            / 60
            * unit["factor"],
            "days": [
                {
                    "date": str(day),
                    "expected": None
                    if contract is None
                    else contract.get(day, 0) * unit["factor"],
                    "closed": day in closed,
                }
                for day in days
            ],
            "rows": self._get_rows(
                employee, lines, first, unit, is_own and set(days) - closed
            ),
            "empty": fingerprint(lines.browse()),
            "can_approve": can_approve,
            "can_reopen": can_approve
            and bool(closed or approved - approved._pan_get_used()),
            "state": self._get_state(
                lines, closed, days, scale == "month" and contract
            ),
            "approvals": [
                {
                    "name": approval.approved_by_id.name or "",
                    "on": fields.Datetime.to_string(approval.approved_on),
                }
                for approval in approvals[:1]
            ],
            **self._get_waiting(lines, closed),
        }

    @api.model
    def save_cell(
        self, employee_id, project_id, task_id, date, seen, lines, scale="week"
    ):
        """Make the hours of one day on one project and task as in ``lines``: a list of ``{id, value, name}``, new
        ones without an id. What is not in it is deleted. Nothing happens when the hours are not as ``seen``."""
        employee = self._get_employee(employee_id)
        if not employee:
            raise UserError(self.env._("There is no employee for your user."))
        day = fields.Date.to_date(date)
        self.env["pan.timesheet.lock"]._touch(employee)
        current = self._search_lines(employee, day, day).filtered(
            lambda line: (
                line.project_id.id == project_id
                and line.task_id.id == (task_id or False)
            )
        )
        changed = fingerprint(current) != seen
        if not changed:
            wanted = self._read_values(employee, lines, current)
            self._write_cell(employee, project_id, task_id, day, current, wanted)
        return {"changed": changed, "week": self.get_week(employee.id, day, scale)}

    # Who

    @api.model
    def _get_employee(self, employee_id=False):
        """The employee whose week this user may see and fill in: their own, or of somebody they approve."""
        user = self.env.user
        if not user.has_group(USER):
            raise AccessError(self.env._("You have no access to timesheets."))
        if employee_id:
            employee = self.env["hr.employee"].sudo().browse(employee_id).exists()
            if employee.user_id != user and not employee._pan_get_approvable():
                raise AccessError(
                    self.env._("You cannot see the timesheets of this employee.")
                )
            return employee
        employees = user.sudo().employee_ids
        return (
            employees.filtered(lambda e: e.company_id == self.env.company) or employees
        )[:1]

    # Projects and tasks

    @api.model
    def _check_project(self, project_id, task_id, optional=False):
        """The project and task, when this user can write hours on them."""
        task = self.env["project.task"].browse(task_id or []).exists()
        if task_id and not task:
            raise UserError(self.env._("This task is not there any more."))
        task.check_access("read")
        project = self.env["project.project"].browse(project_id or []).exists()
        project = project or task.project_id
        if not project:
            if optional and not project_id and not task_id:
                return project, task
            raise UserError(self.env._("Choose a project first."))
        project.check_access("read")
        if task and task.project_id != project:
            raise UserError(
                self.env._(
                    "%(task)s is not a task of %(project)s.",
                    task=task.display_name,
                    project=project.display_name,
                )
            )
        if not project.active or not project.allow_timesheets or project.is_template:
            raise UserError(self.env._("%s takes no timesheets.", project.display_name))
        return project, task

    @api.model
    def _get_usable(self, lines):
        """The projects and tasks of these lines that are still in use, for this user."""
        projects = (
            self.env["project.project"]
            .browse(lines.project_id.ids)
            ._filtered_access("read")
            .filtered(lambda p: p.active and p.allow_timesheets and not p.is_template)
        )
        tasks = (
            self.env["project.task"]
            .browse(lines.task_id.ids)
            ._filtered_access("read")
            .filtered(lambda t: t.active and not t.is_closed)
        )
        return {
            (line.project_id.id, line.task_id.id)
            for line in lines
            if line.project_id.id in projects._ids
            and (not line.task_id or line.task_id.id in tasks._ids)
        }

    @api.model
    def _get_locked(self, lines):
        """The entries among these that this user cannot change here: approved, made of leave, or on a project or task
        they do not see any more."""
        locked = lines.filtered(
            lambda line: line._is_readonly() or line.pan_approval_state == "time_off"
        )
        mine = self.env["account.analytic.line"].browse(lines.ids)
        locked |= lines - mine._filtered_access("write").sudo()
        for name in ("project_id", "task_id"):
            places = self.env[lines[name]._name].browse(lines[name].ids)
            seen = set(places._filtered_access("read").ids)
            locked |= lines.filtered(
                lambda line, name=name, seen=seen: (
                    line[name] and line[name].id not in seen
                )
            )
        return locked

    @api.model
    def _can_add(self, project, task):
        """Whether this user can write new hours here, as ``_check_project`` and Odoo itself decide."""
        project = self.env["project.project"].browse(project.id)
        task = self.env["project.task"].browse(task.id or [])
        return bool(
            project.has_access("read")
            and project.active
            and project.allow_timesheets
            and not project.is_template
            and (
                not task
                or task.has_access("read")
                # Of project_timesheet_holidays: Odoo writes the hours there.
                and not ("is_timeoff_task" in task and task.is_timeoff_task)
            )
        )

    # Reading

    @api.model
    def _search_lines(self, employees, first, last):
        """Their hours, also those on projects this user does not see: the caller checked who asks."""
        return (
            self.env["account.analytic.line"]
            .sudo()
            .search(
                Domain("employee_id", "in", employees.ids)
                & Domain("project_id", "!=", False)
                & Domain("date", ">=", first)
                & Domain("date", "<=", last),
                order="date, id",
            )
        )

    @api.model
    def _get_contract(self, employees, first, last, lines):
        """The hours to compare with the total. Entries made of leave are in that total, so they count here too."""
        contract = {}
        for company, group in employees.grouped("company_id").items():
            # Flexible hours are so many a week: a day or a month has what its weeks give it.
            start, stop = week_of(company, first)[0], week_of(company, last)[1]
            for employee_id, hours in group._pan_expected_hours(start, stop).items():
                contract[employee_id] = hours and {
                    day: value for day, value in hours.items() if first <= day <= last
                }
        for line in lines:
            hours = contract[line.employee_id.id]
            if hours is not None and line.pan_approval_state == "time_off":
                hours[line.date] = hours.get(line.date, 0) + line.unit_amount
        return contract

    @api.model
    def _get_state(self, lines, closed, days, contract=None):
        waiting = self._has_hours(
            lines.filtered(lambda line: line.pan_approval_state == "open")
        )
        has_approved = "approved" in lines.mapped("pan_approval_state")
        return self._choose_state(waiting, has_approved, closed, days, contract)

    @api.model
    def _choose_state(self, waiting, has_approved, closed, days, contract=None):
        """A week is approved when it was closed, up to the day that was done. With the ``contract`` of a month also
        the weeks before and after that one have to be: every working day up to today."""
        today = fields.Date.context_today(self)
        asked = {
            day for day, hours in (contract or {}).items() if hours and day <= today
        }
        if closed.issuperset(days) or (
            closed and not waiting and closed.issuperset(asked)
        ):
            return "approved"
        if closed or has_approved:
            return "partly"
        return "open"

    @api.model
    def _get_open(self, lines):
        """What Approve approves: up to today."""
        today = fields.Date.context_today(self)
        return lines.filtered(
            lambda line: line.pan_approval_state == "open" and line.date <= today
        )

    @api.model
    def _has_hours(self, lines):
        """Entries of 0 hours, as Odoo makes for its own projects, are no work: they go along with the rest."""
        return any(abs(line.unit_amount) > 0.0001 for line in lines)

    @api.model
    def _is_waiting(self, lines, closed):
        """Whether Approve has something to do: open hours, or a week with approved ones that nobody closed."""
        today = fields.Date.context_today(self)
        return self._has_hours(self._get_open(lines)) or (
            not closed
            and any(
                line.pan_approval_state == "approved" and line.date <= today
                for line in lines
            )
        )

    @api.model
    def _get_waiting(self, lines, closed):
        return {
            "waiting": self._is_waiting(lines, closed),
            "seen": fingerprint(self._get_open(lines)),
        }

    @api.model
    def _get_rows(self, employee, lines, first, unit, suggest):
        rows = {}
        locked = self._get_locked(lines)
        reasons = lines._pan_get_lock_reasons()
        by_cell = defaultdict(lines.browse)
        for line in lines:
            by_cell[(line.project_id, line.task_id, line.date)] |= line
        for (project, task, day), entries in by_cell.items():
            if (project, task) not in rows:
                rows[project, task] = self._new_row(project, task)
            row = rows[project, task]
            row["cells"][str(day)] = {
                "value": sum(entries.mapped("unit_amount")) * unit["factor"],
                "seen": fingerprint(entries),
                "lines": [
                    {
                        "id": line.id,
                        "value": line.unit_amount * unit["factor"],
                        "name": "" if line.name == "/" else line.name or "",
                        "locked": line in locked,
                        "reason": reasons.get(line.id, ""),
                        "state": line.pan_approval_state,
                    }
                    for line in entries
                ],
            }
        if suggest:
            # From the start of last week, also when only a day or a month is shown.
            start = week_of(employee.company_id, first)[0] - timedelta(days=7)
            previous = self._search_lines(
                employee, start, first - timedelta(days=1)
            ).filtered(lambda line: line.pan_approval_state != "time_off")
            usable = self._get_usable(previous)
            for line in previous:
                key = (line.project_id, line.task_id)
                if key not in rows and (key[0].id, key[1].id) in usable:
                    rows[key] = self._new_row(*key)
        result = sorted(
            rows.values(),
            key=lambda row: (
                row["project"]["name"].lower(),
                (row["task"] or {"name": ""})["name"].lower(),
            ),
        )
        if suggest:
            known = {(project.id, task.id) for project, task in rows}
            result += self._get_suggestions(employee, first, max(suggest), known)
        return self._add_allocated(result, unit)

    @api.model
    def _new_row(self, project, task):
        return {
            "project": {"id": project.id, "name": project.sudo().display_name},
            "task": task.id and {"id": task.id, "name": task.sudo().display_name},
            "locked": not self._can_add(project, task),
            "suggested": False,
            "cells": {},
        }

    # Writing

    @api.model
    def _read_values(self, employee, lines, current):
        """What the screen sent, in hours. It is checked here, whatever the screen did."""
        unit = employee.company_id._pan_unit()
        stored = {line.id: line.unit_amount for line in current}
        known, new, total = {}, [], 0
        for line in lines:
            value = line.get("value") or 0
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise UserError(self.env._("Type a number of hours."))
            hours = value / unit["factor"]
            line_id = line.get("id")
            if line_id and line_id not in stored:
                raise UserError(self.env._("These hours are not there any more."))
            # A correction below zero, made in a list, stays as it is.
            same = line_id and abs(hours - stored[line_id]) < 0.0001
            if not same and not 0 <= hours <= MAX_HOURS:  # also refuses NaN
                raise UserError(self.env._("Type 0 to 24 hours for one day."))
            total += hours
            name = str(line.get("name") or "").strip()
            values = {"unit_amount": hours, "name": name or "/"}
            if line_id:
                known[line_id] = values
            elif hours:
                new.append(values)
            elif name:
                raise UserError(self.env._("Type a number of hours."))
        if total > MAX_HOURS + 0.001:
            raise UserError(self.env._("Type 0 to 24 hours for one day."))
        return {"known": known, "new": new}

    @api.model
    def _write_cell(self, employee, project_id, task_id, day, current, wanted):
        Line = self.env["account.analytic.line"]
        locked = self._get_locked(current)
        for line in Line.browse(current.ids):
            values = wanted["known"].get(line.id)
            stored = line.sudo()
            if stored in locked:
                if values is None:
                    continue
                # Approved hours say so themselves.
                stored._pan_check_open()
                raise UserError(self.env._("You cannot change these hours."))
            # An entry that had 0 hours is not emptied here: it can be a timer of another app that runs.
            if not values or (stored.unit_amount and not values["unit_amount"]):
                line.unlink()
                continue
            if abs(values["unit_amount"] - stored.unit_amount) < 0.0001:
                del values["unit_amount"]
            if values["name"] == (stored.name or "/"):
                del values["name"]
            if values:
                line.write(values)
        if wanted["new"]:
            project, task = self._check_project(project_id, task_id)
            Line.create(
                [
                    {
                        **values,
                        "employee_id": employee.id,
                        "project_id": project.id,
                        "task_id": task.id,
                        "date": day,
                    }
                    for values in wanted["new"]
                ]
            )

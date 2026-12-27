# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

from ..tools import days_between, period_of
from .hr_employee import APPROVER


class TimesheetWeek(models.AbstractModel):
    _inherit = "pan.timesheet.week"

    @api.model
    def get_team_grid(self, day=False, scale="week"):
        """The hours of everybody this user approves, by day, with the projects and tasks they are on. Hours are hours
        here: ``factor`` makes them days for a company that writes days."""
        if not self.env.user.has_group(APPROVER):
            raise AccessError(self.env._("You do not approve timesheets."))
        company = self.env.company
        first, last = period_of(company, day, scale)
        employees = self._get_team_employees(first, last)
        people = {
            employee: {
                "id": employee.id,
                "name": employee.name,
                "unit": employee.company_id._pan_unit(),
                "rows": {},
                "waiting": False,
                "has_approved": False,
            }
            for employee in employees
        }
        # Added up by the database: a month of a team is thousands of entries.
        groups = (
            self.env["account.analytic.line"]
            .sudo()
            ._read_group(
                Domain("employee_id", "in", employees.ids)
                & Domain("project_id", "!=", False)
                & Domain("date", ">=", first)
                & Domain("date", "<=", last),
                [
                    "employee_id",
                    "project_id",
                    "task_id",
                    "date:day",
                    "pan_approval_state",
                ],
                ["unit_amount:sum", "unit_amount:array_agg"],
            )
        )
        for employee, project, task, date, state, hours, each in groups:
            person = people[employee]
            row = person["rows"].setdefault(
                (project.id, task.id), self._new_grid_row(project, task)
            )
            row["cells"][str(date)] = row["cells"].get(str(date), 0) + hours
            if state == "approved":
                person["has_approved"] = True
            elif state == "open" and any(abs(value) > 0.0001 for value in each):
                person["waiting"] = True
        time_off = (
            self.env["account.analytic.line"]
            .sudo()
            .search(
                Domain("employee_id", "in", employees.ids)
                & Domain("pan_approval_state", "=", "time_off")
                & Domain("date", ">=", first)
                & Domain("date", "<=", last)
            )
        )
        contract = self._get_contract(employees, first, last, time_off)
        closed = self.env["pan.timesheet.approval"]._get_closed_days(
            employees, first, last
        )
        days = days_between(first, last)
        result = []
        for employee, person in people.items():
            if not person["rows"] and not employee.active:
                continue
            expected = contract[employee.id]
            shut = closed[employee.id]
            waiting, has_approved = person.pop("waiting"), person.pop("has_approved")
            result.append(
                {
                    **person,
                    "rows": sorted(
                        person["rows"].values(),
                        key=lambda row: (
                            row["project"]["name"].lower(),
                            (row["task"] or {"name": ""})["name"].lower(),
                        ),
                    ),
                    "expected": expected
                    if expected is None
                    else {str(day): hours for day, hours in expected.items()},
                    "closed": [str(day) for day in sorted(shut)],
                    "state": self._choose_state(
                        waiting,
                        has_approved,
                        shut,
                        days,
                        scale == "month" and expected,
                    ),
                }
            )
        return {
            "scale": scale if scale in ("day", "month") else "week",
            "first": str(first),
            "last": str(last),
            "today": str(fields.Date.context_today(self)),
            "previous": str(
                period_of(company, first - timedelta(days=1), scale)[0],
            ),
            "next": str(last + timedelta(days=1)),
            "days": [str(day) for day in days],
            "people": sorted(result, key=lambda person: (person["name"] or "").lower()),
        }

    @api.model
    def _new_grid_row(self, project, task):
        return {
            "project": {"id": project.id, "name": project.display_name},
            "task": task.id and {"id": task.id, "name": task.display_name},
            "cells": {},
        }

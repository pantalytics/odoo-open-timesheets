# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

from ..tools import days_between, fingerprint, week_of
from .hr_employee import APPROVER


class TimesheetWeek(models.AbstractModel):
    _inherit = "pan.timesheet.week"

    @api.model
    def get_team(self, day=False):
        """Everybody this user approves, with their week."""
        if not self.env.user.has_group(APPROVER):
            raise AccessError(self.env._("You do not approve timesheets."))
        company = self.env.company
        first, last = week_of(company, day)
        employees = self._get_team_employees(first, last)
        people = []
        for company, group in employees.grouped("company_id").items():
            # A company whose weeks start on another day has its own, the one that is most in this one.
            people += self._get_people(
                group, *week_of(company, first + timedelta(days=3))
            )
        return {
            "first": str(first),
            "last": str(last),
            "today": str(fields.Date.context_today(self)),
            # Who has no approver gets one there.
            "can_open_employee": self.env["hr.employee"].has_access("read"),
            "people": sorted(people, key=lambda person: (person["name"] or "").lower()),
        }

    @api.model
    def _get_team_employees(self, first, last):
        """Everybody this user approves. Somebody who left last week still has hours to approve."""
        Employee = self.env["hr.employee"].sudo()
        mine = Employee._pan_approvable_domain()
        employees = Employee.with_user(self.env.user).sudo().search(mine)
        left = Employee.with_context(active_test=False).search(
            mine & Domain("active", "=", False)
        )
        week = timedelta(days=7)
        return (
            employees | self._search_lines(left, first - week, last + week).employee_id
        )

    @api.model
    def _get_people(self, employees, first, last):
        """The week of these employees of one company."""
        lines = self._search_lines(employees, first, last)
        by_employee = lines.grouped("employee_id")
        contract = self._get_contract(employees, first, last, lines)
        closed = self.env["pan.timesheet.approval"]._get_closed_days(
            employees, first, last
        )
        days = days_between(first, last)
        today = fields.Date.context_today(self)
        unit = employees.company_id._pan_unit()
        people = []
        for employee in employees:
            entries = by_employee.get(employee, lines.browse())
            if not entries and not employee.active:
                continue
            expected = contract[employee.id]
            state = self._get_state(entries, closed[employee.id], days)
            until_now = sum(
                entries.filtered(lambda line: line.date <= today).mapped("unit_amount")
            )
            asked = sum(
                hours for day, hours in (expected or {}).items() if day <= today
            )
            people.append(
                {
                    "id": employee.id,
                    "name": employee.name,
                    # What was approved is good as it is.
                    "missing": state != "approved" and asked - until_now > 0.01,
                    "has_approver": bool(employee._pan_get_approver()),
                    "first": str(first),
                    "last": str(last),
                    "unit": unit["name"],
                    "value": sum(entries.mapped("unit_amount")) * unit["factor"],
                    "expected": None
                    if expected is None
                    else sum(expected.values()) * unit["factor"],
                    "open": sum(self._get_open(entries).mapped("unit_amount"))
                    * unit["factor"],
                    "state": state,
                    **self._get_waiting(entries, closed[employee.id]),
                }
            )
        return people

    @api.model
    def approve_week(self, day, people):
        """Approve the week of these people: ``{id, seen}`` each, with the ``first`` day of the week that was shown when
        it is another one. Whose hours are not as they were seen is left out and named."""
        today = fields.Date.context_today(self)
        employees = (
            self.env["hr.employee"].sudo().browse(p["id"] for p in people).exists()
        )
        employees._pan_check_can_approve()
        self.env["pan.timesheet.lock"]._touch(employees)
        by_id = {p["id"]: p for p in people}
        weeks = {
            employee: week_of(
                employee.company_id, by_id[employee.id].get("first") or day
            )
            for employee in employees
        }
        lines, closed = self.env["account.analytic.line"], {}
        if weeks:
            starts, ends = zip(*weeks.values(), strict=True)
            lines = self._search_lines(employees, min(starts), max(ends))
            closed = self.env["pan.timesheet.approval"]._get_closed_days(
                employees, min(starts), max(ends)
            )
        by_employee = lines.grouped("employee_id")
        approved, changed = 0, []
        for employee, (first, last) in weeks.items():
            days = closed[employee.id].intersection(days_between(first, last))
            last = min(last, today)
            entries = by_employee.get(employee, lines.browse()).filtered(
                lambda line, first=first, last=last: first <= line.date <= last
            )
            waiting = self._get_open(entries)
            if fingerprint(waiting) != by_id[employee.id]["seen"]:
                changed.append(employee.name)
            elif self._is_waiting(entries, days):
                waiting.sudo(False)._pan_approve()
                self.env["pan.timesheet.approval"]._close(employee, first, last)
                approved += 1
        return {"approved": approved, "changed": changed}

    @api.model
    def reopen_week(self, day, employee_id):
        """Open the week again. Hours that were used, such as on an invoice, stay approved. When those are all there is,
        nothing changes: nobody could approve the week again."""
        employee = self.env["hr.employee"].sudo().browse(employee_id).exists()
        employee._pan_check_can_approve()
        self.env["pan.timesheet.lock"]._touch(employee)
        first, last = week_of(employee.company_id, day)
        lines = self._search_lines(employee, first, last).filtered(
            lambda line: line.pan_approval_state == "approved"
        )
        used = lines._pan_get_used()
        opened = not lines or bool(lines - used)
        if opened:
            (lines - used).sudo(False)._pan_reopen()
            self.env["pan.timesheet.approval"]._open(employee, first, last)
        return {"opened": opened, "kept": len(used)}

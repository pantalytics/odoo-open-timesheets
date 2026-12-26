# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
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
        first, last = week_of(self.env, day)
        Employee = self.env["hr.employee"].sudo()
        mine = Employee._pan_approvable_domain()
        employees = Employee.with_user(self.env.user).sudo().search(mine)
        # Somebody who left last week still has hours to approve.
        left = Employee.with_context(active_test=False).search(
            mine & Domain("active", "=", False)
        )
        employees |= self._search_lines(left, first, last).employee_id
        employees = employees.sorted(lambda e: (e.name or "").lower())
        lines = self._search_lines(employees, first, last)
        by_employee = lines.grouped("employee_id")
        contract = self._get_contract(employees, first, last, lines)
        closed = self.env["pan.timesheet.approval"]._get_closed_days(
            employees, first, last
        )
        days = days_between(first, last)
        units = {company: company._pan_unit() for company in employees.company_id}
        people = []
        for employee in employees:
            entries = by_employee.get(employee, lines.browse())
            unit = units[employee.company_id]
            expected = contract[employee.id]
            people.append(
                {
                    "id": employee.id,
                    "name": employee.name,
                    "unit": unit["name"],
                    "value": sum(entries.mapped("unit_amount")) * unit["factor"],
                    "expected": None
                    if expected is None
                    else sum(expected.values()) * unit["factor"],
                    "open": sum(self._get_open(entries).mapped("unit_amount"))
                    * unit["factor"],
                    "state": self._get_state(entries, closed[employee.id], days),
                    **self._get_waiting(entries),
                }
            )
        return {
            "first": str(first),
            "last": str(last),
            "today": str(fields.Date.context_today(self)),
            "people": people,
        }

    @api.model
    def approve_week(self, day, people):
        """Approve the week of these people: ``{id, seen}`` each. Whose hours are not as they were seen is left out and
        named."""
        first, last = week_of(self.env, day)
        last = min(last, fields.Date.context_today(self))
        employees = (
            self.env["hr.employee"].sudo().browse(p["id"] for p in people).exists()
        )
        employees._pan_check_can_approve()
        self.env["pan.timesheet.lock"]._touch(employees)
        seen = {p["id"]: p["seen"] for p in people}
        lines = self._search_lines(employees, first, last).grouped("employee_id")
        approved, changed = 0, []
        for employee in employees:
            waiting = self._get_open(
                lines.get(employee, self.env["account.analytic.line"])
            )
            if fingerprint(waiting) != seen[employee.id]:
                changed.append(employee.name)
            elif waiting:
                waiting.sudo(False)._pan_approve()
                self.env["pan.timesheet.approval"]._close(employee, first, last)
                approved += 1
        return {"approved": approved, "changed": changed}

    @api.model
    def reopen_week(self, day, employee_id):
        first, last = week_of(self.env, day)
        employee = self.env["hr.employee"].sudo().browse(employee_id).exists()
        employee._pan_check_can_approve()
        self.env["pan.timesheet.lock"]._touch(employee)
        self._search_lines(employee, first, last).sudo(False)._pan_reopen()
        self.env["pan.timesheet.approval"]._open(employee, first, last)
        return True

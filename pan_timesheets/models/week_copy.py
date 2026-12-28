# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict
from datetime import timedelta

from odoo import api, models
from odoo.exceptions import UserError

from ..tools import fingerprint, week_of


class TimesheetWeek(models.AbstractModel):
    _inherit = "pan.timesheet.week"

    @api.model
    def copy_last_week(self, employee_id, day):
        """The hours of the week before, on the days of this week that have none. So a second time adds nothing. What is
        left out is counted by its reason."""
        employee = self._get_employee(employee_id)
        if not employee:
            raise UserError(self.env._("There is no employee for your user."))
        self.env["pan.timesheet.lock"]._touch(employee)
        first, last = week_of(employee.company_id, day)
        week = timedelta(days=7)
        taken = set(
            self._search_lines(employee, first, last)
            .filtered("unit_amount")
            .mapped("date")
        )
        closed = self.env["pan.timesheet.approval"]._get_closed_days(
            employee, first, last
        )[employee.id]
        contract = employee._pan_expected_hours(first, last, fill=False)[employee.id]
        # A correction below zero belongs to the hours it corrects, not to the week after.
        previous = self._search_lines(employee, first - week, last - week).filtered(
            lambda line: line.pan_approval_state != "time_off" and line.unit_amount > 0
        )
        usable = self._get_usable(previous)
        skipped = defaultdict(int)

        def can_copy(line):
            day = line.date + week
            reasons = {
                "approved": day in closed,
                "no_working_day": contract is not None and not contract.get(day),
                "taken": day in taken,
                "not_in_use": (line.project_id.id, line.task_id.id) not in usable,
            }
            reason = next((name for name, holds in reasons.items() if holds), None)
            if reason:
                skipped[reason] += 1
            return not reason

        lines = self.env["account.analytic.line"].create(
            [
                {
                    "employee_id": employee.id,
                    "project_id": line.project_id.id,
                    "task_id": line.task_id.id,
                    "date": line.date + week,
                    "name": line.name,
                    "unit_amount": line.unit_amount,
                }
                for line in previous.sorted("id").filtered(can_copy)
            ]
        )
        return {
            "copied": len(lines),
            "skipped": dict(skipped),
            "undo": [[line.id, fingerprint(line)] for line in lines.sudo()],
            "week": self.get_week(employee.id, first),
        }

    @api.model
    def undo_copy(self, employee_id, day, copied):
        """Delete what was copied: ``[id, seen]`` each. What was changed since stays, and is counted."""
        employee = self._get_employee(employee_id)
        if not employee:
            raise UserError(self.env._("There is no employee for your user."))
        self.env["pan.timesheet.lock"]._touch(employee)
        first, last = week_of(employee.company_id, day)
        copied = {line_id: seen for line_id, seen in copied}
        lines = self._search_lines(employee, first, last).filtered(
            lambda line: line.id in copied
        )
        same = lines.filtered(lambda line: fingerprint(line) == copied[line.id])
        same.sudo(False).unlink()
        return {
            "kept": len(lines - same),
            "week": self.get_week(employee.id, first),
        }

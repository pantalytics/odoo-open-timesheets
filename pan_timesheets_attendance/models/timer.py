# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from odoo import models


class TimesheetTimer(models.Model):
    _inherit = "pan.timesheet.timer"

    def _get_seconds_elsewhere(self, end):
        """Lunch too, as Odoo takes it off the attendance: also when the user changed projects before or after it."""
        return super()._get_seconds_elsewhere(end) + self._pan_get_lunch(end)

    def _pan_get_lunch(self, end):
        """The seconds of lunch between the start and this end, while its user is checked in."""
        self.ensure_one()
        timer = self.sudo()
        employee = timer.employee_id
        if not employee.company_id.pan_timer_attendance:
            return 0
        Attendance = self.env["hr.attendance"].sudo()
        # At a check in the timer starts a moment later or, on another server, before.
        attendance = Attendance.search(
            [
                ("employee_id", "=", employee.id),
                ("check_in", "<=", timer.started_on + timedelta(minutes=1)),
            ],
            order="check_in desc",
            limit=1,
        )
        end = min(end, attendance.check_out or end)
        if not attendance or end <= timer.started_on:
            return 0
        stretch = Attendance.new(
            {
                "employee_id": employee.id,
                "check_in": timer.started_on,
                "check_out": end,
            }
        )
        whole = (end - timer.started_on).total_seconds()
        return max(0, round(whole - stretch.worked_hours * 3600))

# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models
from odoo.exceptions import UserError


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
        lunch = 0
        for attendance in Attendance.search(
            [
                ("employee_id", "=", employee.id),
                ("check_in", "<", end),
                "|",
                ("check_out", "=", False),
                ("check_out", ">", timer.started_on),
            ]
        ):
            # Odoo says how much of a stretch is work.
            start = max(timer.started_on, attendance.check_in)
            stop = min(end, attendance.check_out or end)
            stretch = Attendance.new(
                {"employee_id": employee.id, "check_in": start, "check_out": stop}
            )
            worked = stretch.worked_hours * 3600
            lunch += max(0, round((stop - start).total_seconds() - worked))
        return lunch

    # A timer from before that waited for an answer

    @api.model
    def stop_timer(self, timer_id, hours=None, day=None):
        waited = self._pan_waits_from_before()
        answer = super().stop_timer(timer_id, hours, day)
        return self._pan_start_after(waited) or answer

    @api.model
    def discard_timer(self, timer_id):
        waited = self._pan_waits_from_before()
        answer = super().discard_timer(timer_id)
        return self._pan_start_after(waited) or answer

    @api.model
    def _pan_waits_from_before(self):
        """The attendance of its user that goes on, when their timer ended before it."""
        timer = self._get_mine()
        employee = timer.employee_id
        if not timer.stopped_on or not employee.company_id.pan_timer_attendance:
            return self.env["hr.attendance"]
        return (
            self.env["hr.attendance"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", employee.id),
                    ("check_out", "=", False),
                    ("check_in", ">=", timer.stopped_on),
                ],
                limit=1,
            )
        )

    @api.model
    def _pan_start_after(self, attendance):
        """The timer that this check in would have started, when nothing is written on the day yet."""
        if not attendance or self._get_mine() or self._get_order_clock(self.env.user):
            return None
        try:
            with self.env.cr.savepoint():
                project = self.get_default_project()
                answer = self.start_timer(project and project["id"])
                timer = self._get_mine()
                written = (
                    self.env["account.analytic.line"]
                    .sudo()
                    .search_count(
                        [
                            ("employee_id", "=", attendance.employee_id.id),
                            ("project_id", "!=", False),
                            ("date", "=", timer._get_day()),
                            ("pan_approval_state", "!=", "time_off"),
                        ],
                        limit=1,
                    )
                )
                if timer and not written:
                    timer.started_on = attendance.check_in
                    answer = self._answer()
        except UserError:
            return None  # the day is approved, or no project is left: the answer itself stands
        return answer

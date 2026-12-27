# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging
from datetime import timedelta

from odoo import models
from odoo.addons.pan_timesheets.models.reminder import USER
from odoo.exceptions import UserError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

_logger = logging.getLogger(__name__)


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    def _attendance_action_change(self, geo_information=None):
        """Check in and out, in the top bar and at a kiosk: this is the one way for both. A time that somebody types
        in the list of attendances is not a moment to start anything."""
        attendance = super()._attendance_action_change(geo_information)
        employee = self.sudo()
        if employee.company_id.pan_timer_attendance and employee.user_id:
            # An error in the attendance itself is not ours to hide.
            self.env.flush_all()
            try:
                with self.env.cr.savepoint():
                    if attendance.sudo().check_out:
                        employee._pan_stop_timer(attendance.sudo())
                    else:
                        employee._pan_start_timer()
            except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                raise  # Odoo does all of it again
            except UserError as error:
                _logger.info("No timer for employee %s: %s", employee.id, error)
            except Exception:  # noqa: BLE001 - whatever is wrong with the timer, the attendance goes on
                _logger.exception("The timer of employee %s failed", employee.id)
        return attendance

    def _pan_get_timer(self):
        """The timer, with the rights and the clock of the employee: at a kiosk nobody is logged in."""
        user = self.user_id
        companies = self.company_id | user.company_ids
        return (
            self.env["pan.timesheet.timer"]
            .with_user(user)
            .with_context(lang=user.lang, tz=user.tz, allowed_company_ids=companies.ids)
        )

    def _pan_start_timer(self):
        """On the project the timer proposes. One that runs already goes on: it has time in it."""
        Timer = self._pan_get_timer()
        if self.user_id.has_group(USER) and not Timer.get_timer():
            project = Timer.get_default_project()
            Timer.start_timer(project and project["id"])

    def _pan_stop_timer(self, attendance):
        """The timer of the user, whatever it is on. Without a project its hours go to the internal project, so that
        the next check in finds no timer waiting. One that ran since the check in has the hours of the attendance:
        Odoo takes the lunch of the working hours off."""
        if not self.user_id.has_group(USER):
            return
        Timer = self._pan_get_timer()
        timer = Timer._get_mine()
        if timer and not timer._get_place()[0]:
            project = self.company_id.internal_project_id
            Week = Timer.env["pan.timesheet.week"]
            if project and Week._can_add(project, timer.task_id.browse()):
                timer.project_id = project
                timer.name = timer.name or Timer.env._("Timer without a project")
        since = timer and abs(timer.started_on - attendance.check_in)
        if timer and since < timedelta(minutes=1) and not timer.stopped_on:
            worked = timedelta(hours=attendance.worked_hours)
            timer.stopped_on = min(timer.started_on + worked, attendance.check_out)
        Timer._end_for(self.user_id)

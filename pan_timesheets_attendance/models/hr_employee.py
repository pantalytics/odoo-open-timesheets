# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging
from datetime import datetime, time

import pytz

from odoo import fields, models
from odoo.addons.pan_timesheets.models.reminder import USER
from odoo.addons.pan_timesheets.models.timer import ASK_AFTER
from odoo.exceptions import UserError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import format_date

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
        if not self.user_id.has_group(USER):
            return
        Timer = self._pan_get_timer()
        self._pan_end_forgotten(Timer)
        if not Timer.get_timer():
            project = Timer.get_default_project()
            Timer.start_timer(project and project["id"])

    def _pan_end_forgotten(self, Timer):
        """Odoo or the office filled in the check out: the timer ran on. It ended then."""
        timer = Timer._get_mine()
        if not timer or timer.stopped_on:
            return
        last = self.env["hr.attendance"].search(
            [("employee_id", "=", self.id), ("check_out", ">=", timer.started_on)],
            order="check_out desc",
            limit=1,
        )
        if last:
            timer.stopped_on = last.check_out
            Timer._end_for(self.user_id)

    def _pan_stop_timer(self, attendance):
        """The timer of the user, whatever it is on. Without a project its hours go to the internal project, so that
        the next check in finds no timer waiting."""
        if not self.user_id.has_group(USER):
            return
        Timer = self._pan_get_timer()
        timer = Timer._get_mine()
        if timer.stopped_on and timer.stopped_on <= attendance.check_in:
            # An older one waits for an answer of its user. This day does not wait along.
            self._pan_write_rest(Timer, attendance)
            return
        if timer and not timer._get_place()[0]:
            project = self.company_id.internal_project_id
            Week = Timer.env["pan.timesheet.week"]
            if project and Week._can_add(project, timer.task_id.browse()):
                timer.project_id = project
                timer.name = timer.name or Timer.env._("Timer without a project")
        Timer._end_for(self.user_id)

    def _pan_write_rest(self, Timer, attendance):
        """What the attendance of this day has above the hours that are on it. Its user reads what cannot be written:
        there is no timer to ask it later."""
        zone = pytz.timezone(self.user_id.tz or self.resource_id.tz or "UTC")
        day = pytz.utc.localize(attendance.check_in).astimezone(zone).date()
        rest = self._pan_get_rest(Timer, day, zone)
        if rest <= 0:
            return
        try:
            with self.env.cr.savepoint():
                if rest > ASK_AFTER:
                    raise UserError(
                        Timer.env._(
                            "More than %s hours are not written by themselves.",
                            ASK_AFTER,
                        )
                    )
                project = Timer.get_default_project()
                project = (
                    project and project["id"] or self.company_id.internal_project_id.id
                )
                Timer.env["pan.timesheet.week"]._check_project(project, False)
                Timer.env["account.analytic.line"].create(
                    {
                        "employee_id": self.id,
                        "project_id": project,
                        "date": day,
                        "name": "/",
                        "unit_amount": Timer._round(rest * 3600, self.company_id),
                    }
                )
        except UserError as error:
            self._pan_tell_not_written(Timer, day, rest, error)

    def _pan_get_rest(self, Timer, day, zone):
        """The hours of all attendances of this day, less what is on the timesheet and what the clock of a work order
        is still counting."""
        first = zone.localize(datetime.combine(day, time.min)).astimezone(pytz.utc)
        last = zone.localize(datetime.combine(day, time.max)).astimezone(pytz.utc)
        attendances = self.env["hr.attendance"].search(
            [
                ("employee_id", "=", self.id),
                ("check_in", ">=", first.replace(tzinfo=None)),
                ("check_in", "<=", last.replace(tzinfo=None)),
                ("check_out", "!=", False),
            ]
        )
        lines = self.env["account.analytic.line"].search(
            [
                ("employee_id", "=", self.id),
                ("project_id", "!=", False),
                ("date", "=", day),
                ("pan_approval_state", "!=", "time_off"),
            ]
        )
        rest = sum(attendances.mapped("worked_hours")) - sum(
            lines.mapped("unit_amount")
        )
        now = fields.Datetime.now()
        for clock in Timer._get_order_clock(self.user_id) or ():
            rest -= (now - clock.started_at).total_seconds() / 3600
        # Less than a minute is no work.
        return rest if rest * 60 >= 1 else 0

    def _pan_tell_not_written(self, Timer, day, hours, error):
        user = self.user_id
        env = Timer.env
        minutes = round(hours * 60)
        text = env._(
            "%(hours)s of %(day)s are not on your timesheet. Fill them in yourself. %(why)s",
            hours=f"{minutes // 60}:{minutes % 60:02d}",
            day=format_date(env, day),
            why=str(error),
        )
        self.env["mail.thread"].message_notify(
            partner_ids=user.partner_id.ids,
            subject=env._("Hours not written"),
            body=text,
        )

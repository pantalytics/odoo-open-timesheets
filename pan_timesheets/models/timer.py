# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging
import math

import pytz

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_date, format_datetime

from .guard import own
from .reminder import USER

_logger = logging.getLogger(__name__)

# A timer that ran longer was probably forgotten.
ASK_AFTER = 10


class TimesheetTimer(models.Model):
    """The timer of a user: one, as the database knows. It becomes hours when it stops, in the same transaction.

    Nobody reads or writes the records over RPC, only through the methods without an underscore. These work for the
    user who calls them and nobody else.
    """

    _name = "pan.timesheet.timer"
    _description = "Timesheet Timer"

    user_id = fields.Many2one(
        "res.users", required=True, ondelete="cascade", readonly=True
    )
    employee_id = fields.Many2one("hr.employee", required=True, ondelete="cascade")
    # Deleting a project does not take the time along: the user chooses another one.
    project_id = fields.Many2one("project.project", ondelete="set null")
    task_id = fields.Many2one("project.task", ondelete="set null")
    name = fields.Char("Description")
    started_on = fields.Datetime(required=True)

    _user_uniq = models.Constraint(
        "UNIQUE(user_id)", "There is a timer running already."
    )

    # What the screen calls

    @api.model
    def get_timer(self):
        """The timer of this user, or False. ``seconds`` is by the clock of the server."""
        timer = self._get_mine()
        if not timer:
            return False
        project, task = timer._get_place()
        return {
            "id": timer.id,
            "project": project.id and {"id": project.id, "name": project.display_name},
            "task": task.id and {"id": task.id, "name": task.display_name},
            "source": timer._get_source_name(),
            "name": timer.name or "",
            "paused": timer._is_paused(),
            "seconds": timer._get_seconds(),
            "day": str(timer._get_day()),
        }

    @api.model
    def start_timer(
        self, project_id=False, task_id=False, name=False, seen=False, source=False
    ):
        """Start one, not on a day that is approved: it could not be stopped. ``seen`` is the timer this screen shows:
        that one is stopped first, and its hours written. ``source`` is a record of another app that decides the project
        and task: ``{"model", "id"}``.

        When another one runs, somebody started it in another tab: nothing happens and the screen shows it.
        """
        self._get_mine()  # refuses who has no timesheets
        source = self._check_source(source)
        if source:
            project_id, task_id = (place.id for place in self._get_source_place(source))
        employee = self._get_employee(project_id, task_id)
        self.env["pan.timesheet.lock"]._touch(employee)
        running = self._get_mine()
        if running.id != (seen or False):
            return self._answer(changed=True)
        project, task = self.env["pan.timesheet.week"]._check_project(
            project_id, task_id, optional=not source
        )
        self._check_other_clock()
        if running:
            if running._get_seconds() > ASK_AFTER * 3600:
                return self._answer(ask=True)
            closed = running._get_closed()
            if closed:
                return self._answer(closed=closed)
            running._book()
        timer = self.sudo().create(
            {
                "user_id": self.env.uid,
                "employee_id": employee.id,
                "project_id": project.id,
                "task_id": task.id,
                "name": (name or "").strip(),
                "started_on": fields.Datetime.now(),
                **self._get_source_values(source),
            }
        )
        if timer._get_closed():
            timer._raise_closed(timer._get_day())
        return self._answer()

    @api.model
    def update_timer(self, timer_id, project_id=False, task_id=False, name=False):
        timer = self._get_mine()
        if timer.id != timer_id:
            return self._answer(changed=True)
        if timer._get_source_project():
            # That record decides where the hours go: only the description is for the user.
            project_id, task_id = (place.id for place in timer._get_place())
        project, task = self.env["pan.timesheet.week"]._check_project(
            project_id, task_id, optional=True
        )
        employee = timer._get_worker(project, task)
        self.env["pan.timesheet.lock"]._touch(employee)
        timer.write(
            {
                "employee_id": employee.id,
                "project_id": project.id,
                "task_id": task.id,
                "name": (name or "").strip(),
            }
        )
        return self._answer()

    @api.model
    def stop_timer(self, timer_id, hours=None, day=None):
        """Write the hours, on the day it was started or on this ``day``. When that day was approved meanwhile the
        answer asks for another one. The timer keeps running when it is refused: the error undoes everything."""
        timer = self._get_mine()
        if timer:
            self.env["pan.timesheet.lock"]._touch(timer.employee_id)
        if timer.id != timer_id:
            return self._answer(changed=True)
        if hours is None and timer._get_seconds() > ASK_AFTER * 3600:
            return self._answer(ask=True)
        day = fields.Date.to_date(day) or None
        closed = not day and timer._get_closed()
        if closed:
            return self._answer(closed=closed)
        timer._book(hours, day)
        return self._answer()

    @api.model
    def discard_timer(self, timer_id):
        timer = self._get_mine()
        if timer.id != timer_id:
            return self._answer(changed=True)
        timer.unlink()
        return self._answer()

    # Behind it

    @api.model
    def _get_mine(self):
        if not self.env.user.has_group(USER):
            raise AccessError(self.env._("You have no access to timesheets."))
        return self.sudo().search([("user_id", "=", self.env.uid)])

    @api.model
    def _answer(self, **flags):
        """What the screen shows next, told to the other tabs of this user too."""
        timer = self.get_timer()
        if not flags:
            self.env.user._bus_send("pan_timesheets.timer", {"timer": timer})
        return {
            "timer": timer,
            "changed": False,
            "ask": False,
            "closed": False,
            **flags,
        }

    @api.model
    def _get_employee(self, project_id, task_id):
        """Who works: the employee of this user in the company of the project, as Odoo chooses it for an entry."""
        employees = self.env.user.sudo().with_context(active_test=True).employee_ids
        task = self.env["project.task"].sudo().browse(task_id or [])
        project = self.env["project.project"].sudo().browse(project_id or [])
        company = task.company_id or project.company_id or self.env.company
        employee = (
            employees.filtered(lambda e: e.company_id == company)
            or employees.filtered(lambda e: e.company_id == self.env.company)
            or employees
        )[:1]
        if not employee:
            raise UserError(self.env._("There is no employee for your user."))
        return employee

    def _get_place(self):
        """The project and task now: a task that moved took its timer along."""
        self.ensure_one()
        timer = self.sudo()
        if timer._get_source_project():
            return self._get_source_place(timer._get_source())
        task = timer.task_id
        if task and not task.project_id:
            task = task.browse()  # made private: the project is what is left
        return task.project_id or timer.project_id, task

    def _get_worker(self, project, task):
        """Whose hours these are when it is on this project: of the company of the project, when that has one."""
        self.ensure_one()
        company = (task.sudo() or project.sudo()).company_id
        if not company or company == self.sudo().employee_id.company_id:
            return self.sudo().employee_id
        return self._get_employee(project.id, task.id)

    def _get_closed(self):
        """False, or the approved day this timer is of, its hours, and the nearest open day until today: a day that is
        still to come is only for the user to choose."""
        self.ensure_one()
        day = self._get_day()
        employee = self._get_worker(*self._get_place())
        nearest = self.env["pan.timesheet.approval"]._get_open_day(
            employee, day, fields.Date.context_today(self)
        )
        if nearest == day:
            return False
        return {
            "day": str(day),
            "nearest": nearest and str(nearest),
            "hours": self._get_hours(),
        }

    def _raise_closed(self, day):
        raise UserError(
            self.env._(
                "Your hours on %s are approved. Ask your approver to reopen them.",
                format_date(self.env, day),
            )
        )

    def _get_seconds(self):
        """Without the time that another clock counted already."""
        self.ensure_one()
        end = self.stopped_on or fields.Datetime.now()
        seconds = (end - self.started_on).total_seconds()
        return max(0, seconds - self._get_seconds_elsewhere(end))

    def _get_hours(self):
        return self._round(self._get_seconds(), self.employee_id.company_id)

    @api.model
    def _round(self, seconds, company):
        """Hours in whole minutes, up to the next step of the company and at least its minimum."""
        minutes = max(1, math.ceil(round(seconds) / 60), company.pan_timer_minimum)
        step = company.pan_timer_rounding
        if step:
            minutes = math.ceil(minutes / step) * step
        return minutes / 60

    def _get_day(self):
        zone = pytz.timezone(
            self.user_id.tz or self.sudo().employee_id.resource_id.tz or "UTC"
        )
        return pytz.utc.localize(self.started_on).astimezone(zone).date()

    @api.model
    def _get_entry_domain(self):
        """For another module: which entry without a description must not get hours of a timer."""
        return []

    def _book(self, hours=None, day=None, uninstall=False):
        """Turn the timer into hours, with the rights of its user. At the uninstallation nobody can choose another day
        or project any more: the hours are written as they are. Of a forgotten one nobody knows them: it leaves 0 hours
        and when it started."""
        self.ensure_one()
        timer = self.sudo()
        project, task = timer._get_place()
        name = timer.name
        if not project and uninstall:
            project = timer.employee_id.company_id.internal_project_id
            name = name or self.env._("Timer without a project")
        if not project:
            raise UserError(
                self.env._("Choose a project first. The timer keeps running.")
            )
        if uninstall and timer._get_seconds() > ASK_AFTER * 3600:
            hours = 0
            started = self.env._(
                "Timer from %s, never stopped",
                format_datetime(self.env, timer.started_on),
            )
            name = " - ".join(filter(None, [name, started]))
            _logger.warning(
                "The forgotten timer of user %s from %s is written with 0 hours",
                timer.user_id.id,
                timer.started_on,
            )
        elif hours is None:
            hours = timer._get_hours()
        elif isinstance(hours, bool) or not isinstance(hours, int | float):
            raise UserError(self.env._("Type a number of hours."))
        elif not 0 < hours <= 24:
            raise UserError(self.env._("Choose more than 0 and at most 24 hours."))
        user = timer.user_id
        Line = (
            self.env["account.analytic.line"]
            .with_user(user)
            .with_context(allowed_company_ids=user.company_ids.ids)
        )
        if uninstall:
            Line = own(Line)
        else:
            Line.env["pan.timesheet.week"]._check_project(project.id, task.id)
        day = day or timer._get_day()
        employee = timer._get_worker(project, task)
        more = timer._get_line_values(day)
        sources = [(name, "=", timer[name].id) for name in self._get_sources().values()]
        entry = Line.browse()
        if not name:
            entry = Line.search(
                [
                    ("employee_id", "=", employee.id),
                    ("project_id", "=", project.id),
                    ("task_id", "=", task.id),
                    ("date", "=", day),
                    ("name", "=", "/"),
                    # The timer of hr_timesheet_time_control, of the OCA, is an entry of 0 hours as long as it runs.
                    ("unit_amount", "!=", 0),
                    ("pan_approval_state", "=", "open"),
                    *sources,
                    *self._get_entry_domain(),
                ],
                limit=1,
            ).filtered(lambda line: not line.readonly_timesheet)
        if entry:
            entry.write({"unit_amount": entry.unit_amount + hours})
        else:
            entry = Line.create(
                {
                    "employee_id": employee.id,
                    "project_id": project.id,
                    "task_id": task.id,
                    "date": day,
                    "name": name or "/",
                    "unit_amount": hours,
                    **more,
                }
            )
        timer.unlink()
        return entry

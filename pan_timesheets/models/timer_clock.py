# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import Counter

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from .reminder import USER
from .timer import ASK_AFTER


class TimesheetTimer(models.Model):
    """The timer next to other clocks: nobody works twice at the same time.

    Field Service (``pan_field_service``) has a clock of its own that writes hours. It is no dependency: what is asked
    of it here is asked only when it is there.
    """

    _inherit = "pan.timesheet.timer"

    # Ended by something else than its user, who still has to say where the hours go.
    stopped_on = fields.Datetime()

    @api.model
    def get_default_project(self):
        """The project to start on: the most used of the last five entries, the latest of two that are equal."""
        self._get_mine()  # refuses who has no timesheets
        Week = self.env["pan.timesheet.week"]
        entries = (
            self.env["account.analytic.line"]
            .sudo()
            .search(
                Domain("employee_id", "in", Week._get_employee().ids)
                & Domain("project_id", "!=", False)
                & Domain("pan_approval_state", "!=", "time_off")
                & Domain("unit_amount", ">", 0)
                & Domain("date", "<=", fields.Date.context_today(self)),
                order="date desc, id desc",
                limit=5,
            )
        )
        used = Counter(entry.project_id for entry in entries)
        task = self.env["project.task"]
        usable = [project for project in used if Week._can_add(project, task)]
        project = max(usable, key=used.get, default=None)
        return bool(project) and {"id": project.id, "name": project.display_name}

    # Another clock

    @api.model
    def _get_order_clock(self, user):
        """The clock of Field Service that runs for this user, when it is there."""
        if "pan.fsm.clock" not in self.env:
            return None
        return (
            self.env["pan.fsm.clock"]
            .sudo()
            .search([("user_id", "=", user.id)], limit=1)
        )

    @api.model
    def _check_other_clock(self):
        clock = self._get_order_clock(self.env.user)
        if clock:
            raise UserError(
                self.env._(
                    "You are working on %s. Stop it first.", clock.order_id.display_name
                )
            )

    def _is_paused(self):
        """Whether it stands still: ended, or as long as the clock of a work order runs."""
        self.ensure_one()
        return bool(self.stopped_on or self._get_order_clock(self.user_id))

    def _get_seconds_elsewhere(self, end):
        """The time between the start and this end that the other clock has: that is on the work order."""
        self.ensure_one()
        clock = self._get_order_clock(self.user_id)
        if clock is None:
            return 0
        stretches = [(running.started_at, end) for running in clock]
        lines = (
            self.env["account.analytic.line"]
            .sudo()
            .search(
                [
                    ("employee_id.user_id", "=", self.user_id.id),
                    ("pan_from_clock", "=", True),
                    ("create_date", ">=", self.started_on),
                ]
            )
        )
        for line in lines:
            stop = line.create_date
            start = fields.Datetime.subtract(stop, hours=line.unit_amount)
            stretches.append((start, stop))
        return sum(
            max(0, (min(stop, end) - max(start, self.started_on)).total_seconds())
            for start, stop in stretches
        )

    # Ended by something else

    @api.model
    def _end_for(self, user):
        """Stop the timer of this user, as something else begins or their day is over. For our own modules and for
        others: it never refuses. Returns whether no timer is left."""
        if not user.has_group(USER):
            return True
        Timer = self.with_user(user).with_context(
            lang=user.lang, tz=user.tz, allowed_company_ids=user.company_ids.ids
        )
        timer = Timer._get_mine()
        if not timer:
            return True
        self.env["pan.timesheet.lock"]._touch(timer.employee_id)
        done = timer._end()
        Timer._answer()
        return done

    def _end(self):
        """Write the hours. When that has to be asked, or cannot be done, the clock stands still and the timer waits
        for its user: the time is not lost, and does not grow either."""
        self.ensure_one()
        if self._get_seconds() <= ASK_AFTER * 3600 and not self._get_closed():
            # What went before is not for this savepoint to take back.
            self.env.flush_all()
            try:
                with self.env.cr.savepoint():
                    self._book()
                return True
            except UserError:
                pass  # and it is asked when the user stops it
        if not self.stopped_on:
            self.stopped_on = fields.Datetime.now()
        return False

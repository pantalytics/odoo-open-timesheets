# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_date

from ..tools import fingerprint
from .guard import is_own, own

OURS = {"pan_approval_state", "pan_approved_by_id", "pan_approved_on"}
# What moves hours to another day or person.
MOVES = {"date", "employee_id", "user_id", "project_id", "task_id"}


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    pan_approval_state = fields.Selection(
        [("open", "Open"), ("approved", "Approved"), ("time_off", "Time Off")],
        "Approval",
        default="open",
        readonly=True,
        copy=False,
    )
    pan_approved_by_id = fields.Many2one(
        "res.users", "Approved By", readonly=True, copy=False
    )
    pan_approved_on = fields.Datetime("Approved On", readonly=True, copy=False)

    # What is locked

    @api.model
    def _pan_unlocked_fields(self):
        """Fields that may change on approved hours. With superuser rights Odoo works out the costs again."""
        return {"amount", *self._get_plan_fnames()} if self.env.su else set()

    @api.model
    def _pan_time_off_fields(self):
        """Where project_timesheet_holidays keeps the leave an entry is made of."""
        return [name for name in ("holiday_id", "global_leave_id") if name in self]

    def _pan_get_lockable(self):
        """The timesheets among these. Entries of leave are Odoo's, which changes them with superuser rights."""
        timesheets = self.sudo().filtered("project_id")
        if self.env.su:
            timesheets = timesheets.filtered(
                lambda line: line.pan_approval_state != "time_off"
            )
        return timesheets

    def _pan_check_open(self):
        """Refuse when any of these is approved, or is in a period that is."""
        lines = self._pan_get_lockable()
        if not lines:
            return
        self.env["pan.timesheet.lock"]._touch(lines.employee_id)
        for line in lines:
            if line.pan_approval_state == "approved":
                line._pan_raise_locked()
        dates = [line.date for line in lines]
        closed = self.env["pan.timesheet.approval"]._get_closed_days(
            lines.employee_id, min(dates), max(dates)
        )
        for line in lines:
            if line.date in closed[line.employee_id.id]:
                line._pan_raise_locked()

    def _pan_raise_locked(self):
        raise UserError(
            self.env._(
                "The hours of %(employee)s on %(date)s are approved. Reopen them first.",
                employee=self.employee_id.name,
                date=format_date(self.env, self.date),
            )
        )

    def _check_can_write(self, values):
        if not is_own(self.env):
            if OURS & set(values):
                self._pan_raise_ours()
            if set(values) - self._pan_unlocked_fields():
                self._pan_check_open()
        return super()._check_can_write(values)

    def _pan_raise_ours(self):
        raise AccessError(
            self.env._("Hours are approved with Approve, and opened with Reopen.")
        )

    @api.model_create_multi
    def create(self, vals_list):
        if is_own(self.env):
            return super().create(vals_list)
        for vals in [*vals_list, self.default_get(list(OURS))]:
            if any(vals.get(name) not in (None, False, "open") for name in OURS):
                self._pan_raise_ours()
        lines = super().create(vals_list)
        # Looks at the records, as a value can come from a default in the context too.
        for line in lines.sudo():
            if (
                line.pan_approval_state != "open"
                or line.pan_approved_by_id
                or line.pan_approved_on
            ):
                self._pan_raise_ours()
        if self.env.su:
            names = self._pan_time_off_fields()
            time_off = lines.filtered(lambda line: any(line[name] for name in names))
            if time_off:
                own(time_off).write({"pan_approval_state": "time_off"})
        lines._pan_check_open()
        return lines

    def write(self, vals):
        if is_own(self.env):
            return super().write(vals)
        # Another module may take the day from a field of its own, such as a start time.
        before = self._pan_get_days()
        result = super().write(vals)
        if MOVES & set(vals) or self._pan_get_days() != before:
            self._pan_check_open()
        return result

    def _pan_get_days(self):
        return {line.id: (line.date, line.employee_id.id) for line in self.sudo()}

    @api.ondelete(at_uninstall=False)
    def _unlink_except_pan_approved(self):
        self._pan_check_open()

    def _compute_project_id(self):
        # A task that moves to another project does not take approved hours along.
        lines = self.filtered(lambda line: line.pan_approval_state != "approved")
        super(AccountAnalyticLine, lines)._compute_project_id()

    def _is_readonly(self):
        return super()._is_readonly() or self.pan_approval_state == "approved"

    # Approve and reopen a selection

    def _pan_approve(self):
        """Approve these, after the caller made sure that the user saw them."""
        lines = self.sudo().filtered(
            lambda line: (
                line.project_id
                and line.employee_id
                and line.pan_approval_state == "open"
            )
        )
        lines.employee_id._pan_check_can_approve()
        self.env["pan.timesheet.lock"]._touch(lines.employee_id)
        own(lines).write(
            {
                "pan_approval_state": "approved",
                "pan_approved_by_id": self.env.uid,
                "pan_approved_on": fields.Datetime.now(),
            }
        )
        return lines

    def _pan_reopen(self):
        lines = self.sudo().filtered(lambda line: line.pan_approval_state == "approved")
        lines.employee_id._pan_check_can_approve()
        self.env["pan.timesheet.lock"]._touch(lines.employee_id)
        lines._pan_check_reopen()
        own(lines).write(
            {
                "pan_approval_state": "open",
                "pan_approved_by_id": False,
                "pan_approved_on": False,
            }
        )
        return lines

    def _pan_get_used(self):
        """Those of these approved hours that something counts on, such as an invoice: they are not opened again."""
        return self.browse()

    def _pan_get_lock_reasons(self):
        """Why these cannot be changed, in a word for the screen: ``{id: word}``."""
        return {
            line.id: self.env._("Approved")
            for line in self
            if line.pan_approval_state == "approved"
        }

    def _pan_check_reopen(self):
        """Raise when any of these approved hours was used."""
        if self._pan_get_used():
            raise UserError(self.env._("These hours were used and stay approved."))

    def action_pan_approve(self):
        self.check_access("read")
        today = fields.Date.context_today(self)
        lines = self.filtered(
            lambda line: (
                line.project_id
                and line.employee_id
                and line.pan_approval_state == "open"
                and line.date <= today
            )
        )
        if not lines:
            raise UserError(self.env._("There is nothing to approve here."))
        lines.sudo().employee_id._pan_check_can_approve()
        wizard = self.env["pan.timesheet.approve"].create(
            {"line_ids": [(6, 0, lines.ids)], "seen": fingerprint(lines)}
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Approve"),
            "res_model": wizard._name,
            "res_id": wizard.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
        }

    def action_pan_reopen(self):
        self.check_access("read")
        lines = self._pan_reopen()
        if not lines:
            raise UserError(self.env._("There is nothing to reopen here."))
        for employee in lines.employee_id:
            dates = set(
                lines.filtered(lambda line: line.employee_id == employee).mapped("date")
            )
            for day in dates:
                self.env["pan.timesheet.approval"]._open(employee, day, day)
        return {"type": "ir.actions.client", "tag": "soft_reload"}

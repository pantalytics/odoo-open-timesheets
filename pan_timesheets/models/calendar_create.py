# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.tools import format_date

from .hr_employee import APPROVER

MOST_NAMED = 5


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    @api.model_create_multi
    def create(self, vals_list):
        """Several days at once in the calendar: the days that are approved are left out and named, the others are
        written. As Odoo does there with the days somebody does not work. This key in the context only leaves out."""
        if self.env.context.get("timesheet_calendar"):
            locked = self._pan_get_calendar_locked(vals_list)
            if locked:
                self._pan_tell_locked(locked)
                vals_list = [vals for vals in vals_list if vals not in locked]
                if not vals_list:
                    return self.browse()
        return super().create(vals_list)

    @api.model
    def _pan_get_calendar_locked(self, vals_list):
        """Those on a day of their employee that is approved. Only for whom this user may write hours: about anybody
        else nothing is told, and Odoo refuses."""
        mine = self.env.user.employee_id.id
        today = fields.Date.context_today(self)
        places = [
            (
                vals,
                vals.get("employee_id", mine),
                fields.Date.to_date(vals.get("date")) or today,
            )
            for vals in vals_list
        ]
        employees = (
            self.env["hr.employee"]
            .sudo()
            .browse({who for __, who, __ in places if who})
        ).exists()
        is_approver = self.env.user.has_group(APPROVER)
        employees = employees.filtered(
            lambda employee: (
                employee.user_id == self.env.user
                or (is_approver and employee.company_id in self.env.companies)
            )
        )
        if not employees:
            return []
        self.env["pan.timesheet.lock"]._touch(employees)
        days = [day for __, __, day in places]
        closed = self.env["pan.timesheet.approval"]._get_closed_days(
            employees, min(days), max(days)
        )
        return [vals for vals, who, day in places if day in closed[who]]

    @api.model
    def _pan_tell_locked(self, locked):
        """The word goes the way Odoo's own about this does: a new record is all the calendar gets as an answer."""
        mine = self.env.user.employee_id.id
        by_employee = {}
        for vals in locked:
            by_employee.setdefault(vals.get("employee_id", mine), []).append(
                format_date(
                    self.env, vals.get("date") or fields.Date.context_today(self)
                )
            )
        names = []
        for employee_id, days in by_employee.items():
            shown = ", ".join(days[:MOST_NAMED])
            if len(days) > MOST_NAMED:
                shown += ", …"
            if employee_id != mine:
                employee = self.env["hr.employee"].sudo().browse(employee_id)
                shown = f"{employee.name} ({shown})"
            names.append(shown)
        self.env.user._bus_send(
            "simple_notification",
            {
                "type": "warning",
                "sticky": True,
                "message": self.env._(
                    "Not created, already approved: %s", ", ".join(names)
                ),
            },
        )

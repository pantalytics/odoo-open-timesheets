# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models

from ..tools import days_between


class TimesheetApproval(models.Model):
    """A period of an employee that is approved: no hours are added to it until it is reopened.

    Only our own methods write here. A reopened period stays as the history of who approved and who reopened.
    """

    _name = "pan.timesheet.approval"
    _description = "Timesheet Approval"
    _order = "date_from desc, id desc"
    _rec_name = "employee_id"

    employee_id = fields.Many2one(
        "hr.employee", required=True, index=True, ondelete="cascade", readonly=True
    )
    company_id = fields.Many2one(related="employee_id.company_id", store=True)
    date_from = fields.Date("From", required=True, readonly=True)
    date_to = fields.Date("To", required=True, readonly=True)
    approved_by_id = fields.Many2one("res.users", "Approved By", readonly=True)
    approved_on = fields.Datetime("Approved On", readonly=True)
    reopened_by_id = fields.Many2one("res.users", "Reopened By", readonly=True)
    reopened_on = fields.Datetime("Reopened On", readonly=True)

    _dates_check = models.Constraint(
        "CHECK(date_from <= date_to)", "A period ends after it starts."
    )

    @api.model
    def _search_closed(self, employees, first, last):
        return self.sudo().search(
            [
                ("employee_id", "in", employees.ids),
                ("reopened_on", "=", False),
                ("date_from", "<=", last),
                ("date_to", ">=", first),
            ]
        )

    @api.model
    def _get_closed_days(self, employees, first, last):
        """The days that are approved: ``{employee id: {day}}``."""
        result = defaultdict(set)
        for period in self._search_closed(employees, first, last):
            result[period.employee_id.id].update(
                days_between(max(first, period.date_from), min(last, period.date_to))
            )
        return result

    @api.model
    def _get_open_day(self, employee, day, until):
        """This day, or when it is approved the nearest one up to ``until`` that is not, or None."""
        first, last = day - timedelta(days=62), max(day, until)
        closed = self._get_closed_days(employee, first, last)[employee.id]
        return min(
            (d for d in days_between(first, last) if d not in closed),
            key=lambda d: abs(d - day),
            default=None,
        )

    @api.model
    def _close(self, employee, first, last):
        closed = self._get_closed_days(employee, first, last)[employee.id]
        if set(days_between(first, last)) - closed:
            self.sudo().create(
                {
                    "employee_id": employee.id,
                    "date_from": first,
                    "date_to": last,
                    "approved_by_id": self.env.uid,
                    "approved_on": fields.Datetime.now(),
                }
            )

    @api.model
    def _open(self, employee, first, last):
        """Open these days. What the approval has before and after them stays approved."""
        for period in self._search_closed(employee, first, last):
            kept = []
            if period.date_from < first:
                kept.append((period.date_from, first - timedelta(days=1)))
            if period.date_to > last:
                kept.append((last + timedelta(days=1), period.date_to))
            for date_from, date_to in kept:
                period.copy({"date_from": date_from, "date_to": date_to})
            period.write(
                {
                    "reopened_by_id": self.env.uid,
                    "reopened_on": fields.Datetime.now(),
                }
            )

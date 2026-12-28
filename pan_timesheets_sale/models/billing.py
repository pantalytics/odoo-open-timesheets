# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.addons.pan_timesheets.tools import week_of
from odoo.exceptions import UserError
from odoo.fields import Domain

RATE = "pan_billing_rate"
LEADERBOARD = "pan_billing_leaderboard"
# What Community calls these hours: everything a customer pays for, however it is invoiced.
BILLABLE = {
    "billable_time",
    "billable_fixed",
    "billable_milestones",
    "billable_manual",
    "timesheet_revenues",
}


class ResCompany(models.Model):
    _inherit = "res.company"

    pan_billing_rate = fields.Boolean("Billing Rate Indicators")
    pan_billing_leaderboard = fields.Boolean("Billing Rate Leaderboard")

    def write(self, vals):
        """Without the indicators there is no leaderboard, and turning them on again does not bring it back."""
        if RATE in vals and not vals[RATE]:
            vals = {**vals, LEADERBOARD: False}
        return super().write(vals)

    def _pan_has_leaderboard(self):
        self.ensure_one()
        company = self.sudo()
        return company[RATE] and company[LEADERBOARD]


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    pan_billing_rate = fields.Boolean(
        related="company_id.pan_billing_rate", readonly=False
    )
    pan_billing_leaderboard = fields.Boolean(
        related="company_id.pan_billing_leaderboard", readonly=False
    )

    @api.onchange("pan_billing_rate")
    def _onchange_pan_billing_rate(self):
        if not self.pan_billing_rate:
            self.pan_billing_leaderboard = False


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    pan_billable_target = fields.Float(
        "Billable Target in Hours", groups="hr.group_hr_user"
    )
    pan_billable_target_shown = fields.Float(
        "Monthly Billable Target",
        compute="_compute_pan_billable_target_shown",
        inverse="_inverse_pan_billable_target_shown",
        groups="hr.group_hr_user",
    )
    pan_billable_target_unit = fields.Selection(
        [("hours", "Hours"), ("days", "Days")],
        "Unit",
        compute="_compute_pan_billable_target_shown",
        groups="hr.group_hr_user",
    )
    pan_has_billing_rate = fields.Boolean(
        related="company_id.pan_billing_rate",
        groups="hr.group_hr_user",
        export_string_translation=False,
    )

    _pan_billable_target_check = models.Constraint(
        "CHECK(pan_billable_target BETWEEN 0 AND 744)",
        "A billable target is not below zero, and not more than the hours of a month.",
    )

    @api.depends("pan_billable_target", "company_id.timesheet_encode_uom_id")
    def _compute_pan_billable_target_shown(self):
        for employee in self:
            unit = (employee.company_id or self.env.company)._pan_unit()
            employee.pan_billable_target_shown = (
                employee.pan_billable_target * unit["factor"]
            )
            employee.pan_billable_target_unit = unit["name"]

    def _inverse_pan_billable_target_shown(self):
        for employee in self:
            unit = (employee.company_id or self.env.company)._pan_unit()
            employee.pan_billable_target = (
                employee.pan_billable_target_shown / unit["factor"]
            )


class TimesheetWeek(models.AbstractModel):
    _inherit = "pan.timesheet.week"

    # What the screen calls

    @api.model
    def get_week(self, employee_id=False, day=False, scale="week"):
        week = super().get_week(employee_id, day, scale)
        if week.get("is_own"):
            employee = self._get_employee(employee_id)
            if employee.company_id.sudo()[RATE]:
                week["billing"] = self._pan_get_billing(employee, day, scale)
        return week

    @api.model
    def get_leaderboard(self, day=False, scale="week"):
        """Everybody in the company of this user with hours in the month, best first. Of the others only who they are and
        their hours: not their target, and so not how near they are to it."""
        employee = self._get_employee()
        if not self._pan_may_compare(employee):
            raise UserError(self.env._("There is no leaderboard in your company."))
        month = self._pan_get_month(employee, day, scale)
        people = self._pan_get_people(employee.company_id)
        hours = self._pan_add_up_month(people, month)
        return {
            "month": str(month[0]),
            "unit": employee.company_id._pan_unit()["name"],
            "rate": self._pan_rank(employee, people, hours, "billable"),
            "total": self._pan_rank(employee, people, hours, "total"),
            "tip": self.env["pan.timesheet.tip"]._get_tip(),
        }

    # The month

    @api.model
    def _pan_get_month(self, employee, day, scale="week"):
        """The month of a week: the one of today when that is in it, else the one with most of its days."""
        if scale in ("day", "month"):
            day = fields.Date.to_date(day) or fields.Date.context_today(self)
            start = day.replace(day=1)
            return start, start + relativedelta(months=1, days=-1)
        first, last = week_of(employee.company_id or self.env.company, day)
        today = fields.Date.context_today(self)
        middle = today if first <= today <= last else first + timedelta(days=3)
        start = middle.replace(day=1)
        return start, start + relativedelta(months=1, days=-1)

    @api.model
    def _pan_add_up_month(self, employees, month):
        """The hours of these employees in one query: ``{employee id: {total, approved, billable, billable_approved}}``.
        The caller checked who asks. Time off is in the total, as in the week, and never billable."""
        found = defaultdict(lambda: defaultdict(float))
        groups = (
            self.env["account.analytic.line"]
            .sudo()
            ._read_group(
                Domain("employee_id", "in", employees.ids)
                & Domain("project_id", "!=", False)
                & Domain("date", ">=", month[0])
                & Domain("date", "<=", month[1]),
                ["employee_id", "timesheet_invoice_type", "pan_approval_state"],
                ["unit_amount:sum"],
            )
        )
        for employee, kind, state, hours in groups:
            sums = found[employee.id]
            names = ["total"]
            if kind in BILLABLE and state != "time_off":
                names.append("billable")
            if state == "approved":
                names += [f"{name}_approved" for name in names]
            for name in names:
                sums[name] += hours
        return found

    @api.model
    def _pan_get_billing(self, employee, day, scale="week"):
        """The month of this employee, and when the company compares people, who is ahead."""
        month = self._pan_get_month(employee, day, scale)
        compare = self._pan_may_compare(employee)
        people = employee
        if compare:
            people |= self._pan_get_people(employee.company_id)
        hours = self._pan_add_up_month(people, month)
        factor = employee.company_id._pan_unit()["factor"]
        mine, target = hours[employee.id], employee.pan_billable_target
        names = ("billable", "billable_approved", "total", "total_approved")
        billing = {
            "month": str(month[0]),
            **{name: mine[name] * factor for name in names},
            "target": target * factor,
            "percent": self._pan_get_percent(mine["billable"], target),
        }
        if compare:
            billing["top"] = self._pan_rank(employee, people, hours, "billable", 3)
        return billing

    @api.model
    def _pan_get_percent(self, billable, target):
        """Rounded down: 100 is a target that is reached."""
        return int(max(billable, 0) / target * 100 + 0.0001) if target else 0

    # The leaderboard

    @api.model
    def _pan_may_compare(self, employee):
        """Only for who works in this company themselves, and may still get in."""
        company = employee.company_id
        return bool(
            company
            and company in self.env.user.company_ids
            and company._pan_has_leaderboard()
        )

    @api.model
    def _pan_get_people(self, company):
        return self.env["hr.employee"].sudo().search([("company_id", "=", company.id)])

    @api.model
    def _pan_rank(self, employee, people, hours, name, limit=None):
        """Those with hours, by how much of their target is billable or by all their hours."""

        def score(person):
            value = hours[person.id][name]
            if name == "total":
                return value
            target = person.pan_billable_target
            return value / target if target else 0

        ranked = sorted(
            ((score(person), person) for person in people),
            key=lambda pair: (-round(pair[0], 6), pair[1].name.lower(), pair[1].id),
        )
        factor = employee.company_id._pan_unit()["factor"]
        return [
            {
                "id": person.id,
                "name": person.name,
                "value": hours[person.id][name] * factor,
                **self._pan_get_own(employee, person, hours, name),
            }
            for value, person in ranked[:limit]
            if value > 0.000001
        ]

    @api.model
    def _pan_get_own(self, employee, person, hours, name):
        """What only the person themselves gets to see."""
        if person != employee:
            return {}
        own = {"is_own": True}
        if name == "billable":
            own["percent"] = self._pan_get_percent(
                hours[person.id][name], person.pan_billable_target
            )
        return own

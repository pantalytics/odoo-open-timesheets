# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime, time, timedelta

import pytz
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools import get_lang

from ..tools import week_of

ADMINISTRATOR = "hr_timesheet.group_timesheet_manager"
DAYS = [
    ("1", "Monday"),
    ("2", "Tuesday"),
    ("3", "Wednesday"),
    ("4", "Thursday"),
    ("5", "Friday"),
    ("6", "Saturday"),
    ("7", "Sunday"),
]
KINDS = ("employee", "approver")
INTERVALS = [("weeks", "Every week"), ("months", "Every month")]
# What decides when a reminder goes out, and of which kind.
TIMING = {
    f"pan_remind_{kind}{suffix}": {kind}
    for kind in KINDS
    for suffix in ("", "_interval", "_delay")
}
TIMING["pan_week_start"] = set(KINDS)


class ResCompany(models.Model):
    _inherit = "res.company"

    pan_week_start = fields.Selection(
        DAYS,
        "First Day of the Week",
        compute="_compute_pan_week_start",
        store=True,
        readonly=False,
        required=True,
        precompute=True,
    )
    pan_timer_minimum = fields.Integer(
        "Minimum Duration", help="Minutes a timer writes at least."
    )
    pan_timer_rounding = fields.Integer(
        "Rounding", help="Minutes a timer is rounded up to."
    )
    pan_remind_employee = fields.Boolean("Remind Employees")
    pan_remind_employee_interval = fields.Selection(
        INTERVALS, "Employee Reminder Interval", default="weeks", required=True
    )
    pan_remind_employee_delay = fields.Integer("Employee Reminder Days", default=1)
    pan_remind_employee_next = fields.Datetime("Next Employee Reminder", readonly=True)
    pan_remind_employee_until = fields.Date("Employees Reminded Until", readonly=True)
    pan_remind_approver = fields.Boolean("Remind Approvers")
    pan_remind_approver_interval = fields.Selection(
        INTERVALS, "Approver Reminder Interval", default="weeks", required=True
    )
    pan_remind_approver_delay = fields.Integer("Approver Reminder Days", default=3)
    pan_remind_approver_next = fields.Datetime("Next Approver Reminder", readonly=True)
    pan_remind_approver_until = fields.Date("Approvers Reminded Until", readonly=True)

    _pan_timer_check = models.Constraint(
        "CHECK(pan_timer_minimum BETWEEN 0 AND 480 AND pan_timer_rounding BETWEEN 0 AND 480)",
        "Choose 0 to 480 minutes for the timer.",
    )
    _pan_remind_check = models.Constraint(
        "CHECK(pan_remind_employee_delay BETWEEN 1 AND 28 AND pan_remind_approver_delay BETWEEN 1 AND 28)",
        "A reminder goes out 1 to 28 days after the end.",
    )

    def _compute_pan_week_start(self):
        """Once, for a new company and at the installation: another language later does not move the weeks."""
        for company in self:
            lang = company.partner_id.lang
            company.pan_week_start = (
                get_lang(company.env, lang).week_start if lang else "1"
            )

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        for company in companies:
            for kind in KINDS:
                if company[f"pan_remind_{kind}"]:
                    company._pan_plan_reminder(kind)
        return companies

    def write(self, vals):
        timing = TIMING.keys() & vals.keys()
        before = {company: {name: company[name] for name in timing} for company in self}
        result = super().write(vals)
        for company, old in before.items():
            # Settings writes what did not change too: that moves no reminder.
            changed = [TIMING[name] for name in timing if company[name] != old[name]]
            for kind in set().union(*changed):
                company._pan_plan_reminder(kind)
        return result

    def _pan_zone(self):
        self.ensure_one()
        company = self.sudo()
        return pytz.timezone(
            company.resource_calendar_id.tz or company.partner_id.tz or "UTC"
        )

    def _pan_plan_reminder(self, kind):
        """The period after the last one that was done. Turning it on is no reason for a mail: that starts with the
        period that is running now, and with what was not mailed before it was turned off."""
        self.ensure_one()
        name, until = f"pan_remind_{kind}_next", f"pan_remind_{kind}_until"
        if not self[f"pan_remind_{kind}"]:
            self[name] = False
            return
        if not self[name]:
            now = pytz.utc.localize(fields.Datetime.now()).astimezone(self._pan_zone())
            running = self._pan_period(kind, now.date())
            start = running[0] - timedelta(days=1)
            self[until] = max(start, self[until] or start)
        following = self[until] + timedelta(days=1)
        self[name] = self._pan_reminder_moment(kind, self._pan_period(kind, following))

    def _pan_period(self, kind, day):
        """The week or the month with this day in it."""
        if self[f"pan_remind_{kind}_interval"] == "months":
            first = day.replace(day=1)
            return first, first + relativedelta(months=1, days=-1)
        return week_of(self, day)

    def _pan_reminder_moment(self, kind, period):
        """8:00 on the clock of the company, some days after the end, in UTC."""
        day = period[1] + timedelta(days=self[f"pan_remind_{kind}_delay"])
        wall = self._pan_zone().localize(datetime.combine(day, time(8)))
        return wall.astimezone(pytz.utc).replace(tzinfo=None)

    def _pan_administrators(self):
        """Who approves for everybody here."""
        return self.env["res.users"].search(
            [
                ("all_group_ids", "in", self.env.ref(ADMINISTRATOR).ids),
                ("company_ids", "in", self.ids),
                ("share", "=", False),
            ]
        )

    # Hours or days

    def _pan_unit(self):
        """What people write: hours or days, and how many of those are in an hour."""
        self.ensure_one()
        company = self.sudo()
        unit = company.timesheet_encode_uom_id
        factor = company.project_time_mode_id._compute_quantity(
            1.0, unit, round=False, raise_if_failure=False
        )
        return {
            "name": "days" if unit == self.env.ref("uom.product_uom_day") else "hours",
            "factor": factor or 1.0,
        }

    def _pan_format(self, hours):
        """Hours as people of this company write them, for a mail."""
        unit = self._pan_unit()
        if unit["name"] == "days":
            return self.env._("%s days", f"{hours * unit['factor']:.2f}")
        minutes = round(hours * 60)
        return f"{minutes // 60}:{minutes % 60:02d}"

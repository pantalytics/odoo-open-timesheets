# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class TimesheetTimer(models.Model):
    _inherit = "pan.timesheet.timer"

    def _get_line_values(self, day):
        """The time it started, as the OCA keeps that on the hours. It takes the day from there, so not when the user
        chose another one."""
        values = super()._get_line_values(day)
        Line = self.env["account.analytic.line"]
        if Line._convert_datetime_to_date(self.started_on) == day:
            values["date_time"] = self.started_on
        return values

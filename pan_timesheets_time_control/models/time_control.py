# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class TimeControlMixin(models.AbstractModel):
    """The OCA's timer is an entry of 0 hours that gets its hours at the end. Next to ours a user would have two, and
    the same time could be written twice. So nothing starts one any more; one that runs can still be stopped."""

    _inherit = "hr.timesheet.time_control.mixin"

    def _compute_show_time_control(self):
        super()._compute_show_time_control()
        for record in self:
            if record.show_time_control == "start":
                record.show_time_control = False


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    def _compute_show_time_control(self):
        super()._compute_show_time_control()
        for line in self:
            if line.show_time_control == "resume":
                line.show_time_control = False

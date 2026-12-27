# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models


class TimesheetTimer(models.Model):
    _inherit = "pan.timesheet.timer"

    @api.model
    def _get_entry_domain(self):
        """Somebody chose who pays for that entry: not for what comes after."""
        return [*super()._get_entry_domain(), ("is_so_line_edited", "=", False)]

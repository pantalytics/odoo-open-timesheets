# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        """The timer that runs, for the top bar. Without the key there is no timer for this user."""
        result = super().session_info()
        if self.env.user.has_group("hr_timesheet.group_hr_timesheet_user"):
            result["pan_timer"] = self.env["pan.timesheet.timer"].get_timer()
        return result

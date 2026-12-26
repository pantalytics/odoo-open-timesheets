# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class TimesheetsAnalysisReport(models.Model):
    _inherit = "timesheets.analysis.report"

    pan_approval_state = fields.Selection(
        [("open", "Open"), ("approved", "Approved"), ("time_off", "Time Off")],
        "Approval",
        readonly=True,
    )

    @api.model
    def _select(self):
        return super()._select() + ", A.pan_approval_state AS pan_approval_state"

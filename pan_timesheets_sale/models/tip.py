# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class TimesheetTip(models.Model):
    """What is next to the leaderboard: another one every day, the same for everybody."""

    _name = "pan.timesheet.tip"
    _description = "Leaderboard Tip"
    _rec_name = "text"
    _order = "sequence, id"

    text = fields.Char("Tip", required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    @api.model
    def _get_tip(self):
        tips = self.sudo().search([])
        day = fields.Date.context_today(self).toordinal()
        return tips[day % len(tips)].text if tips else ""

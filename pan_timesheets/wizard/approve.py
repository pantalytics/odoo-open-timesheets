# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError

from ..tools import fingerprint


class TimesheetApprove(models.TransientModel):
    """Shows the selected hours as they are now. Those, and no others, are approved."""

    _name = "pan.timesheet.approve"
    _description = "Approve Timesheets"

    line_ids = fields.Many2many(
        "account.analytic.line", string="Timesheets", readonly=True
    )
    seen = fields.Char(readonly=True)
    hours = fields.Float(compute="_compute_hours")

    @api.depends("line_ids")
    def _compute_hours(self):
        for wizard in self:
            wizard.hours = sum(wizard.line_ids.mapped("unit_amount"))

    def action_approve(self):
        self.ensure_one()
        self.env["pan.timesheet.lock"]._touch(self.line_ids.sudo().employee_id)
        if fingerprint(self.line_ids) != self.seen:
            raise UserError(
                self.env._("These hours were changed meanwhile. Select them again.")
            )
        self.line_ids._pan_approve()
        return {"type": "ir.actions.client", "tag": "soft_reload"}

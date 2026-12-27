# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError


class TimesheetTimer(models.Model):
    _inherit = "pan.timesheet.timer"

    # The name of the field on the hours.
    ticket_id = fields.Many2one("helpdesk.ticket", ondelete="set null")

    @api.model
    def _get_sources(self):
        return {**super()._get_sources(), "helpdesk.ticket": "ticket_id"}

    @api.model
    def _check_source(self, source):
        record = super()._check_source(source)
        if record and record._name == "helpdesk.ticket":
            if not record.project_id or not record.sudo().team_id.allow_timesheet:
                raise UserError(
                    self.env._("%s takes no timesheets.", record.display_name)
                )
        return record

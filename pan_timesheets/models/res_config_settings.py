# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    pan_week_start = fields.Selection(
        related="company_id.pan_week_start", readonly=False, required=True
    )
    pan_timer_minimum = fields.Integer(
        related="company_id.pan_timer_minimum", readonly=False
    )
    pan_timer_rounding = fields.Integer(
        related="company_id.pan_timer_rounding", readonly=False
    )
    pan_remind_employee = fields.Boolean(
        related="company_id.pan_remind_employee", readonly=False
    )
    pan_remind_employee_interval = fields.Selection(
        related="company_id.pan_remind_employee_interval", readonly=False, required=True
    )
    pan_remind_employee_delay = fields.Integer(
        related="company_id.pan_remind_employee_delay", readonly=False
    )
    pan_remind_employee_next = fields.Datetime(
        related="company_id.pan_remind_employee_next"
    )
    pan_remind_approver = fields.Boolean(
        related="company_id.pan_remind_approver", readonly=False
    )
    pan_remind_approver_interval = fields.Selection(
        related="company_id.pan_remind_approver_interval", readonly=False, required=True
    )
    pan_remind_approver_delay = fields.Integer(
        related="company_id.pan_remind_approver_delay", readonly=False
    )
    pan_remind_approver_next = fields.Datetime(
        related="company_id.pan_remind_approver_next"
    )

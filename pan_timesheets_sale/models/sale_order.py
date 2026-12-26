# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models
from odoo.fields import Domain


class SaleOrder(models.Model):
    _inherit = "sale.order"

    pan_to_approve = fields.Float(
        "Hours to Approve",
        compute="_compute_pan_to_approve",
        compute_sudo=True,
        groups="hr_timesheet.group_hr_timesheet_user",
    )

    def _pan_to_approve_domain(self):
        """The hours that are not delivered yet because nobody approved them."""
        orders = self.filtered("company_id.pan_invoice_approved")
        return (
            Domain("order_id", "in", orders.ids)
            & Domain("project_id", "!=", False)
            & Domain("so_line.product_id.invoice_policy", "=", "delivery")
            & Domain("pan_approval_state", "=", "open")
            & Domain("timesheet_invoice_id", "=", False)
        )

    def _compute_pan_to_approve(self):
        hours = dict(
            self.env["account.analytic.line"]._read_group(
                self._pan_to_approve_domain(), ["order_id"], ["unit_amount:sum"]
            )
        )
        for order in self:
            order.pan_to_approve = (
                hours.get(order, 0) * order.company_id._pan_unit()["factor"]
            )

    def action_pan_to_approve(self):
        action = self.action_view_timesheet()
        action["domain"] = list(self._pan_to_approve_domain())
        return action

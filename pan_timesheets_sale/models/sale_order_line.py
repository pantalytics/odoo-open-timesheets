# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models
from odoo.fields import Domain


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    @api.depends(
        "company_id.pan_invoice_approved",
        "analytic_line_ids.pan_approval_state",
        "analytic_line_ids.timesheet_invoice_id.state",
        "analytic_line_ids.timesheet_invoice_id.payment_state",
    )
    def _compute_qty_delivered(self):
        super()._compute_qty_delivered()

    def _timesheet_compute_delivered_quantity_domain(self):
        domain = super()._timesheet_compute_delivered_quantity_domain()
        return [*domain, *self._pan_approved_domain()]

    def _pan_approved_domain(self):
        """Which hours count for these items. In a company that wants it the approved ones, and those that were
        invoiced before: without them an order would ask for its money back."""
        companies = self.company_id.filtered("pan_invoice_approved")
        if not companies:
            return []
        return list(
            Domain("so_line.company_id", "not in", companies.ids)
            | Domain("so_line.product_id.invoice_policy", "!=", "delivery")
            | Domain("pan_approval_state", "=", "approved")
            | self.env["account.analytic.line"]._pan_billed_domain()
        )

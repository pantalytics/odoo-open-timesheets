# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    @api.model
    def _timesheet_domain_get_invoiced_lines(self, sale_line_delivery):
        domain = super()._timesheet_domain_get_invoiced_lines(sale_line_delivery)
        domain = [*domain, *sale_line_delivery._pan_approved_domain()]
        elsewhere = self._pan_get_elsewhere(sale_line_delivery, domain)
        return [*domain, ("id", "not in", elsewhere.ids)] if elsewhere else domain

    def _pan_get_elsewhere(self, item, domain):
        """Hours without a link that are on another invoice all the same, as that one was posted again. This invoice is
        not made of them when the new hours are enough for its quantity."""
        lines = self.env["account.analytic.line"].sudo()
        if len(item) != 1 or not item._pan_is_approved_only():
            return lines
        start, end = self.env.context.get("pan_invoice_period") or (None, None)
        lines = lines.search(item._pan_period_domain(domain, start, end))
        elsewhere = (
            lines._pan_get_on_whole_invoice()
            if item._pan_has_credit()
            else lines._pan_get_on_invoice()
        )
        new = item._pan_add_up(lines - elsewhere)[item.id]
        quantity = self.product_uom_id._compute_quantity(
            self.quantity, item.product_uom_id, round=False
        )
        return elsewhere if new >= quantity - 0.0001 else elsewhere.browse()

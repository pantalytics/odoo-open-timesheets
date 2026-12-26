# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models
from odoo.fields import Domain


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    @api.depends(
        "company_id.pan_invoice_approved",
        "qty_invoiced",
        "analytic_line_ids.pan_approval_state",
        "analytic_line_ids.timesheet_invoice_id.state",
        "analytic_line_ids.timesheet_invoice_id.payment_state",
    )
    def _compute_qty_delivered(self):
        super()._compute_qty_delivered()

    def _prepare_qty_delivered(self):
        """Never less than what was invoiced, as long as there are hours for it: a credit note for a part takes the
        link to the invoice off all of the hours, and the order would credit them a second time."""
        delivered = super()._prepare_qty_delivered()
        short = self.filtered(
            lambda item: (
                item.qty_delivered_method == "timesheet"
                and item._pan_is_approved_only()
                and item.qty_invoiced_at_date > delivered[item]
            )
        )
        if short:
            domain = super()._timesheet_compute_delivered_quantity_domain()
            worked = short.sudo()._get_delivered_quantity_by_analytic(domain)
            for item in short:
                hours = worked.get(item.id or item._origin.id, 0)
                delivered[item] = max(
                    delivered[item], min(hours, item.qty_invoiced_at_date)
                )
        return delivered

    def _recompute_qty_to_invoice(self, start_date, end_date):
        """Of the hours of a period never more than what is left: those of an invoice that was cancelled and posted
        again after they were opened are not linked to it any more."""
        super()._recompute_qty_to_invoice(start_date, end_date)
        for item in self:
            if (
                item.qty_delivered_method == "timesheet"
                and item._pan_is_approved_only()
            ):
                left = max(0, item.qty_delivered - item.qty_invoiced)
                if item.qty_to_invoice > left:
                    status = item.invoice_status
                    item.qty_to_invoice = left
                    item.invoice_status = status

    def _pan_is_approved_only(self):
        """Whether only the approved hours of this item are invoiced."""
        return bool(
            self.company_id.pan_invoice_approved
            and self.product_id.invoice_policy == "delivery"
        )

    def _pan_falls_short(self, entries):
        """Whether the approved hours are enough for what was invoiced, and without these not any more."""
        self.ensure_one()
        domain = Domain("project_id", "!=", False) & Domain(self._pan_approved_domain())
        now, then = (
            self._get_delivered_quantity_by_analytic(list(d)).get(self.id, 0)
            for d in (domain, domain & Domain("id", "not in", entries.ids))
        )
        invoiced = self.qty_invoiced
        return then < invoiced - 0.0001 and now >= invoiced - 0.0001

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

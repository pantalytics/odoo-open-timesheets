# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict

from odoo import api, models
from odoo.fields import Domain


class SaleOrderLine(models.Model):
    """With the option on, an order item behaves as in Odoo if the open hours did not exist. Hours that were invoiced
    already are the exception: open or not, they count up to what they were invoiced for, so that the order never asks
    for that money back. The table of cases is in docs/DESIGN.md, and in tests/test_rule.py."""

    _inherit = "sale.order.line"

    def _pan_is_approved_only(self):
        """Whether only the approved hours of this item are invoiced."""
        return bool(
            self.company_id.pan_invoice_approved
            and self.qty_delivered_method == "timesheet"
            and self.product_id.invoice_policy == "delivery"
        )

    def _pan_approved_domain(self):
        """The first half of the rule: open hours do not exist for these items."""
        items = self.filtered(lambda item: item._pan_is_approved_only())
        if not items:
            return []
        return list(
            Domain("so_line", "not in", items.ids)
            | Domain("pan_approval_state", "=", "approved")
        )

    def _timesheet_compute_delivered_quantity_domain(self):
        domain = super()._timesheet_compute_delivered_quantity_domain()
        return [*domain, *self._pan_approved_domain()]

    @api.depends(
        "company_id.pan_invoice_approved",
        "qty_invoiced",
        "analytic_line_ids.pan_approval_state",
        "analytic_line_ids.timesheet_invoice_id.state",
        "analytic_line_ids.pan_earlier_invoice_ids.state",
    )
    def _compute_qty_delivered(self):
        super()._compute_qty_delivered()

    def _prepare_qty_delivered(self):
        """The second half: open hours that were invoiced fill what the approved ones leave of the invoices."""
        delivered = super()._prepare_qty_delivered()
        items = self.filtered(lambda item: item._pan_is_approved_only())
        opened = items._pan_get_invoiced("open")
        if opened:
            hours = items._pan_add_up(opened)
            approved = items._pan_add_up(opened.so_line._pan_get_invoiced("approved"))
            for item in items:
                key = item.id or item._origin.id
                left = max(0, item.qty_invoiced_at_date - approved[key])
                delivered[item] += min(hours[key], left)
        return delivered

    def _pan_get_invoiced(self, state):
        """The hours of these items in this state that are on an invoice that counts."""
        lines = self.env["account.analytic.line"].sudo()
        if not self.ids:
            return lines
        domain = super()._timesheet_compute_delivered_quantity_domain()
        return lines.search(
            Domain(domain)
            & Domain("so_line", "in", self.ids)
            & Domain("pan_approval_state", "=", state)
            & (
                Domain("timesheet_invoice_id", "!=", False)
                | Domain("pan_earlier_invoice_ids", "!=", False)
            )
        )._pan_get_on_invoice()

    def _pan_add_up(self, lines):
        """The quantity of these hours by item, in the unit of the item."""
        if not lines:
            return defaultdict(float)
        return self.sudo()._get_delivered_quantity_by_analytic(
            [("id", "in", lines.ids)]
        )

    def _pan_get_invoices(self):
        """The invoices of this item that count, as in Odoo's invoiced quantity, and for how much after their credit
        notes: ``{invoice: quantity}``."""
        invoices, credited = defaultdict(float), defaultdict(float)
        for line in self.sudo().invoice_lines:
            move = line.move_id
            if move.state == "cancel" and move.payment_state != "invoicing_legacy":
                continue
            quantity = line.product_uom_id._compute_quantity(
                line.quantity, self.product_uom_id, round=False
            )
            if move.move_type == "out_invoice":
                invoices[move] += quantity
            elif move.move_type == "out_refund":
                credited[move.reversed_entry_id] += quantity
        return {move: invoices[move] - credited[move] for move in invoices}

    @api.model
    def _pan_period_domain(self, domain, start, end):
        """This domain, for the days of a period."""
        first = [("date", ">=", start)] if start else []
        last = [("date", "<=", end)] if end else []
        return [*domain, *first, *last]

    def _pan_has_credit(self):
        """Whether there is a credit note as Odoo looks for it, to invoice no more than what is left of the total."""
        return any(
            move.state == "posted"
            and move.move_type == "out_refund"
            and move.reversed_entry_id
            for move in self.sudo().invoice_lines.move_id
        )

    def _recompute_qty_to_invoice(self, start_date, end_date):
        """What the wizard invoices. Odoo adds up the hours without a link to an invoice. Some of those are on an invoice
        all the same: it was cancelled, the hours were opened, and it was posted again. They are not invoiced twice."""
        super()._recompute_qty_to_invoice(start_date, end_date)
        items = self.filtered(lambda item: item._pan_is_approved_only())
        if not items:
            return
        domain = Domain(items._timesheet_compute_delivered_quantity_domain())
        domain &= Domain("so_line", "in", items.ids)
        lines = self.env["account.analytic.line"].sudo().search(domain)
        within = lines.filtered_domain(
            self._pan_period_domain([], start_date, end_date)
        )
        unlinked = items._pan_add_up(within - within._pan_get_on_whole_invoice())
        lines -= lines._pan_get_on_invoice()
        everywhere = items._pan_add_up(lines)
        period = bool(start_date or end_date)
        lines = lines.filtered_domain(self._pan_period_domain([], start_date, end_date))
        new = items._pan_add_up(lines)
        for item in items:
            most = item.qty_delivered - item.qty_invoiced
            has_credit = item._pan_has_credit()
            if period and not has_credit:
                # New hours of other days are for another invoice. After a credit note Odoo looks at the total only.
                most -= everywhere[item.id] - new[item.id]
            if new[item.id] or period:
                most = max(most, new[item.id])
            if has_credit and (period or unlinked[item.id]):
                most = min(most, max(0, unlinked[item.id]))
            if item.qty_to_invoice > most:
                status = item.invoice_status
                item.qty_to_invoice = most
                item.invoice_status = status

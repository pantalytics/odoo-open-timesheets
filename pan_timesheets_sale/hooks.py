# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


import logging

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """Which hours the invoices with a credit note were made of: Odoo took the link off all of them, also when only a
    part was credited."""
    credits = (
        env["account.move.line"]
        .sudo()
        .search(
            [
                ("move_id.move_type", "=", "out_refund"),
                ("move_id.state", "=", "posted"),
                ("move_id.reversed_entry_id.move_type", "=", "out_invoice"),
                ("sale_line_ids.qty_delivered_method", "=", "timesheet"),
                ("sale_line_ids.product_id.invoice_policy", "=", "delivery"),
            ]
        )
    )
    for item in credits.sale_line_ids:
        if not _explain(item, credits.move_id.reversed_entry_id):
            _logger.warning(
                "Order %s: check which hours of %s were invoiced before its credit note",
                item.order_id.name,
                item.display_name,
            )


def _explain(item, credited):
    """Mark the hours of the invoices of this order item with a credit note, never more than those were for. Returns
    whether that is certain."""
    lines = item.env["account.analytic.line"].search(
        [("so_line", "=", item.id), ("project_id", "!=", False)], order="date, id"
    )
    free = lines.filtered(lambda line: not line.timesheet_invoice_id)
    invoices = item._pan_get_invoices()
    # What the hours with a link explain already: an invoice for the rest after a credit note has them all.
    left = sum(invoices.values()) - _add_up(item, lines._pan_get_linked())
    certain = True
    for invoice in (credited & item.invoice_lines.move_id).sorted("create_date"):
        if min(left, invoices.get(invoice, 0)) <= 0:
            continue
        gross = sum(
            line.product_uom_id._compute_quantity(
                line.quantity, item.product_uom_id, round=False
            )
            for line in invoice.invoice_line_ids & item.invoice_lines
        )
        most = min(gross, left + gross - invoices[invoice])
        left -= invoices[invoice]
        made_of = free.filtered(
            lambda line, invoice=invoice: line.create_date <= invoice.create_date
        )
        if abs(_add_up(item, made_of) - most) > 0.001:
            certain = False
            made_of = _take(item, made_of, most)
        made_of.write({"pan_earlier_invoice_ids": [(4, invoice.id)]})
        free -= made_of
    return certain


def _take(item, lines, most):
    """The first of these that fit in this quantity."""
    taken = lines.browse()
    for line in lines:
        if _add_up(item, taken) >= most:
            break
        if _add_up(item, taken | line) <= most + 0.001:
            taken |= line
    return taken


def _add_up(item, lines):
    """In the unit of the order item, rounded as Odoo does for what was delivered."""
    total = sum(
        line.product_uom_id._compute_quantity(
            line.unit_amount, item.product_uom_id, round=False
        )
        for line in lines
    )
    return item.product_uom_id.round(total, rounding_method="HALF-UP")


def uninstall_hook(env):
    """What was delivered is stored with only the approved hours: count all of them again, as Odoo does."""
    companies = env["res.company"].sudo().search([("pan_invoice_approved", "=", True)])
    companies.write({"pan_invoice_approved": False})
    env.flush_all()

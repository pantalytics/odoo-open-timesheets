# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models

from .analytic_line import EARLIER, LINK


class AccountMoveReversal(models.TransientModel):
    _inherit = "account.move.reversal"

    def reverse_moves(self, is_modify=False):
        """Reverse and Create Invoice: Odoo takes the hours with a link along to the new invoice. Those that are on the
        old one without a link, as it was cancelled, the hours were opened, and it was posted again, go along too: they
        would be invoiced twice."""
        lines = self.env["account.analytic.line"].sudo()
        if is_modify:
            moves = self.move_ids.filtered(lambda move: move.move_type == "out_invoice")
            lines = lines.search(
                [(EARLIER, "in", moves.ids), (LINK, "not in", moves.ids)]
            )
            lines = lines._pan_filter_invoiced(
                lambda line, invoices: any(
                    invoices.get(move, 0) > 0.0001 for move in line[EARLIER] & moves
                )
            )
        result = super().reverse_moves(is_modify)
        if lines:
            made = self.new_move_ids.filtered(lambda m: m.move_type == "out_invoice")
            for item, hours in lines.grouped("so_line").items():
                invoice = (made.invoice_line_ids & item.sudo().invoice_lines).move_id
                if invoice:
                    hours.write({EARLIER: [(4, invoice[0].id)]})
        return result

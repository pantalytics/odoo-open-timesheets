# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models
from odoo.exceptions import UserError
from odoo.fields import Domain

SALES = {"so_line", "is_so_line_edited"}


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    @api.model
    def _pan_unlocked_fields(self):
        """Which order item pays is for Sales, also after the approval. An invoice is linked with superuser rights."""
        names = super()._pan_unlocked_fields()
        if self.env.su:
            names |= SALES | {"timesheet_invoice_id"}
        elif self.env.user.has_group("sales_team.group_sale_salesman"):
            names |= SALES
        return names

    @api.model
    def _pan_billed_domain(self):
        """Hours on an invoice that counts: not a cancelled or a reversed one."""
        return (
            Domain("timesheet_invoice_id", "!=", False)
            & Domain("timesheet_invoice_id.payment_state", "!=", "reversed")
            & (
                Domain("timesheet_invoice_id.state", "!=", "cancel")
                | Domain("timesheet_invoice_id.payment_state", "=", "invoicing_legacy")
            )
        )

    def _pan_get_used(self):
        return super()._pan_get_used() | self._pan_get_billed()

    def _pan_get_billed(self):
        """The approved hours that an invoice counts on. A credit note for a part takes the link to the invoice off all
        of them, so there the quantity on the order item says it."""
        lines = self.sudo()
        billed = lines.filtered_domain(self._pan_billed_domain())
        for item, entries in (lines - billed).grouped("so_line").items():
            if item._pan_is_approved_only() and item._pan_falls_short(entries):
                billed |= entries
        return self.browse(billed.ids)

    def _pan_check_reopen(self):
        billed = self._pan_get_billed().sudo()
        if billed:
            invoices = billed.timesheet_invoice_id or (
                billed.so_line.invoice_lines.move_id.filtered(
                    lambda move: (
                        move.move_type == "out_invoice" and move.state != "cancel"
                    )
                )
            )
            raise UserError(
                self.env._(
                    "These hours are on invoice %s. Cancel it first.",
                    ", ".join(invoice.display_name for invoice in invoices),
                )
            )
        super()._pan_check_reopen()

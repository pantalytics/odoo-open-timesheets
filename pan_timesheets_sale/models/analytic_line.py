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

    def _pan_check_reopen(self):
        super()._pan_check_reopen()
        billed = self.sudo().filtered_domain(self._pan_billed_domain())
        if billed:
            raise UserError(
                self.env._(
                    "These hours are on invoice %s. Cancel it first.",
                    ", ".join(
                        invoice.display_name for invoice in billed.timesheet_invoice_id
                    ),
                )
            )

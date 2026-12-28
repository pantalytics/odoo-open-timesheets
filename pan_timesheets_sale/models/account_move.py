# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class AccountMove(models.Model):
    _inherit = "account.move"

    def _link_timesheets_to_invoice(self, start_date=None, end_date=None):
        """The period, for who finds the hours of each line."""
        moves = self.with_context(pan_invoice_period=(start_date, end_date))
        return super(AccountMove, moves)._link_timesheets_to_invoice(
            start_date, end_date
        )

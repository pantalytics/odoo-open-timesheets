# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models
from odoo.exceptions import UserError

from .analytic_line import EARLIER, LINK


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    def _pan_check_merge(self):
        """Of hours that were ever on an invoice, also a cancelled one, each entry says which. And an order item that
        somebody chose by hand does not go away unseen."""
        lines = self.sudo()
        if lines[LINK] or lines[EARLIER]:
            raise UserError(self.env._("Invoiced entries cannot be merged."))
        chosen = {(line.so_line, line.is_so_line_edited) for line in lines}
        if len(chosen) > 1 and any(edited for __, edited in chosen):
            raise UserError(
                self.env._(
                    "These entries cannot be merged, they differ in: %s",
                    lines._fields["so_line"]._description_string(self.env),
                )
            )
        return super()._pan_check_merge()

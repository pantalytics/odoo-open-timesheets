# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

SALES = {"so_line", "is_so_line_edited"}
LINK = "timesheet_invoice_id"
# With another value of these the hours are not those of the cancelled invoice any more.
WORK = {"unit_amount", "date", "employee_id", "project_id", "task_id", "so_line"}


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    # The link to the invoice: Odoo makes it with superuser rights, and only hides it on the screen

    def _check_can_write(self, values):
        if LINK in values and not self.env.su:
            self._pan_raise_link()
        return super()._check_can_write(values)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        # The records, as it can come from a default in the context: that is never Odoo's, superuser rights or not.
        if not self.env.su or self.env.context.get(f"default_{LINK}"):
            if lines.sudo()[LINK]:
                self._pan_raise_link()
        return lines

    def write(self, vals):
        changes = WORK & set(vals)
        result = super().write(vals)
        if changes:
            self._pan_forget_invoice()
        return result

    def _pan_raise_link(self):
        raise AccessError(
            self.env._("Hours are linked to an invoice by creating the invoice.")
        )

    def _pan_forget_invoice(self):
        """Take the link to an invoice that does not count off these: it would count again when that invoice is posted
        after all, with hours that nobody approved. The order item stays what it was."""
        lines = self.sudo().filtered(LINK)
        lines -= lines.filtered_domain(self._pan_billed_domain())
        lines = lines.filtered(lambda line: line.so_line._pan_is_approved_only())
        with self.env.protecting([self._fields["so_line"]], lines):
            lines.write({LINK: False})

    def _pan_reopen(self):
        lines = super()._pan_reopen()
        lines._pan_forget_invoice()
        return lines

    @api.model
    def _pan_unlocked_fields(self):
        """Which order item pays is for Sales, also after the approval. An invoice is linked with superuser rights."""
        names = super()._pan_unlocked_fields()
        if self.env.su:
            names |= SALES | {LINK}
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

    def _pan_get_lock_reasons(self):
        """Also of open hours: those that were invoiced before the option was turned on are Odoo's to lock."""
        reasons = super()._pan_get_lock_reasons()
        billed = self.sudo().filtered_domain(self._pan_billed_domain())
        billed |= self.browse(reasons)._pan_get_billed()
        return reasons | dict.fromkeys(billed.ids, self.env._("Invoiced"))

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

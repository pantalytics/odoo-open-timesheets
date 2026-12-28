# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

SALES = {"so_line", "is_so_line_edited"}
LINK = "timesheet_invoice_id"
EARLIER = "pan_earlier_invoice_ids"
# With another value of these the hours are not those of the cancelled invoice any more.
WORK = {"unit_amount", "date", "employee_id", "project_id", "task_id", "so_line"}


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    # Odoo takes the link away with a credit note, also one for a part, and we do when hours are opened again. Which
    # hours an invoice was made of is still a fact then, and not something to work out of quantities.
    pan_earlier_invoice_ids = fields.Many2many(
        "account.move",
        "pan_timesheet_earlier_invoice",
        "line_id",
        "invoice_id",
        "Earlier Invoices",
        readonly=True,
        copy=False,
        groups="account.group_account_invoice",
        export_string_translation=False,
    )

    # The link to the invoice: Odoo makes it with superuser rights, and only hides it on the screen

    def _check_can_write(self, values):
        if {LINK, EARLIER} & set(values) and not self.env.su:
            self._pan_raise_link()
        return super()._check_can_write(values)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        # The records, as it can come from a default in the context: that is never Odoo's, superuser rights or not.
        defaults = {f"default_{LINK}", f"default_{EARLIER}"} & set(self.env.context)
        if not self.env.su or defaults:
            if lines.sudo()[LINK] or lines.sudo()[EARLIER]:
                self._pan_raise_link()
        return lines

    def write(self, vals):
        linked = {}
        if LINK in vals:
            linked = self.sudo().filtered(LINK).grouped(LINK)
        result = super().write(vals)
        for invoice, lines in linked.items():
            if invoice.id != vals[LINK]:
                lines.write({EARLIER: [(4, invoice.id)]})
        if WORK & set(vals):
            self._pan_forget_invoice()
        return result

    def _compute_so_line(self):
        """Another item, because the task or the project got one: the cancelled invoice of the item before is not of
        this one."""
        before = {line: line.so_line for line in self.sudo() if line.id and line[LINK]}
        super()._compute_so_line()
        moved = [line.id for line, item in before.items() if line.so_line != item]
        self.browse(moved)._pan_forget_invoice()

    def _pan_raise_link(self):
        raise AccessError(
            self.env._("Hours are linked to an invoice by creating the invoice.")
        )

    def _pan_forget_invoice(self):
        """Take the link to an invoice that does not count off these: it would lock and bill them again when that
        invoice is posted after all. The order item stays what it was."""
        lines = self.sudo().filtered(
            lambda line: line[LINK] and line.so_line._pan_is_approved_only()
        )
        lines -= lines._pan_get_linked()
        if lines:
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
            names |= SALES | {LINK, EARLIER}
        elif self.env.user.has_group("sales_team.group_sale_salesman"):
            names |= SALES
        return names

    # On an invoice that counts: not cancelled, and with the order item of these hours on it

    def _pan_get_linked(self):
        """Those that are linked to it."""
        return self._pan_filter_invoiced(lambda line, invoices: line[LINK] in invoices)

    def _pan_get_on_invoice(self):
        """Those, and the ones that were, as long as not all of it is credited."""
        return self._pan_filter_invoiced(
            lambda line, invoices: (
                line[LINK] in invoices
                or any(invoices.get(move, 0) > 0.0001 for move in line[EARLIER])
            )
        )

    def _pan_get_on_whole_invoice(self):
        """Those on an invoice without a credit note: where Odoo has the link still."""
        return self._pan_filter_invoiced(
            lambda line, invoices: (
                line[LINK] in invoices
                or any(
                    invoices.get(move, 0) > 0.0001
                    and "posted" not in move.reversal_move_ids.mapped("state")
                    for move in line[EARLIER]
                )
            )
        )

    def _pan_filter_invoiced(self, check):
        lines = self.sudo()
        found = lines.browse()
        for item, entries in lines.grouped("so_line").items():
            invoices = item._pan_get_invoices() if item else {}
            if invoices:
                found |= entries.filtered(
                    lambda line, invoices=invoices: check(line, invoices)
                )
        return found

    def _pan_get_billing(self):
        """The invoices that count on these approved hours: ``{line id: invoices}``. After a credit note for a part
        hours can be opened as long as the others are enough for the rest of the invoice."""
        linked = self._pan_get_linked()
        result = {line.id: line[LINK] for line in linked}
        for item, lines in (self.sudo() - linked).grouped("so_line").items():
            if not item._pan_is_approved_only():
                continue
            approved = item._pan_get_invoiced("approved")
            for invoice, quantity in item._pan_get_invoices().items():
                made_of = approved.filtered(
                    lambda line, invoice=invoice: invoice in line[LINK] | line[EARLIER]
                )
                mine = made_of & lines
                left = item._pan_add_up(made_of - mine)[item.id]
                if mine and left < quantity - 0.0001:
                    for line in mine:
                        result[line.id] = result.get(line.id, invoice) | invoice
        return result

    def _pan_get_used(self):
        return super()._pan_get_used() | self.browse(self._pan_get_billing())

    def _pan_get_lock_reasons(self):
        """Also of open hours: those that were invoiced before the option was turned on are Odoo's to lock."""
        reasons = super()._pan_get_lock_reasons()
        billed = [
            *self._pan_get_linked().ids,
            *self.browse(reasons)._pan_get_billing(),
        ]
        return reasons | dict.fromkeys(billed, self.env._("Invoiced"))

    def _pan_check_reopen(self):
        billing = self._pan_get_billing()
        if billing:
            invoices = self.env["account.move"].sudo().union(*billing.values())
            raise UserError(
                self.env._(
                    "These hours are on invoice %s. Cancel it first.",
                    ", ".join(invoice.display_name for invoice in invoices),
                )
            )
        super()._pan_check_reopen()

    @api.model
    def _pan_waiting_domain(self):
        """Open hours that no invoice has: of a cancelled one they wait again."""
        return Domain("pan_approval_state", "=", "open") & (
            Domain(LINK, "=", False)
            | (
                Domain(f"{LINK}.state", "=", "cancel")
                & Domain(f"{LINK}.payment_state", "!=", "invoicing_legacy")
            )
        )

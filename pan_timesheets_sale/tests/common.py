# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from odoo import fields
from odoo.addons.sale_timesheet.tests.common import TestCommonSaleTimesheet
from odoo.exceptions import UserError
from odoo.tests import new_test_user


class SaleCase(TestCommonSaleTimesheet):
    """An order with two entries of an employee: 3 and 5 hours."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.day = fields.Date.today()
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.partner_a.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.product_delivery_timesheet3.id,
                            "product_uom_qty": 10,
                        },
                    )
                ],
            }
        )
        cls.order.action_confirm()
        cls.item = cls.order.order_line
        cls.task = cls.item.task_id
        cls.boss = new_test_user(
            cls.env, "sale_boss", groups="hr_timesheet.group_timesheet_manager"
        )
        cls.env["hr.employee"].create({"name": "Boss", "user_id": cls.boss.id})
        cls.one = cls.write_hours(3)
        cls.two = cls.write_hours(5)

    @classmethod
    def write_hours(cls, hours, **values):
        return cls.env["account.analytic.line"].create(
            {
                "employee_id": cls.employee_user.id,
                "project_id": cls.task.project_id.id,
                "task_id": cls.task.id,
                "date": cls.day,
                "unit_amount": hours,
                **values,
            }
        )

    def approve(self, lines):
        action = lines.with_user(self.boss).action_pan_approve()
        wizard = self.env[action["res_model"]].with_user(self.boss)
        wizard.browse(action["res_id"]).action_approve()

    def reopen(self, lines):
        lines.with_user(self.boss).action_pan_reopen()

    def credit(self, invoice, quantity):
        wizard = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"journal_id": invoice.journal_id.id})
        )
        wizard.refund_moves()
        wizard.new_move_ids.invoice_line_ids.quantity = quantity
        wizard.new_move_ids.action_post()


class RuleCase(SaleCase):
    """Plays a series of steps on an order, such as "a8 invoice credit=2 b4": what they mean is in test_rule.py."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        (cls.one | cls.two).unlink()

    def start(self, steps, plain):
        """A new order, in plain Odoo or with the option on."""
        self.company.pan_invoice_approved = not plain and "on" not in steps.split()
        self.order = self.order.copy()
        self.order.action_confirm()
        self.item = self.order.order_line
        self.task = self.item.task_id
        self.entries, self.invoices = {}, []

    def play(self, steps, plain, noise=False):
        """Do this on a new order. Returns its numbers."""
        self.start(steps, plain)
        for step in steps.split():
            if noise:
                self.write_on_order(5, self.get_day("b"))
            self.do(step, plain)
        if noise:
            self.write_on_order(5, self.day)
        return self.numbers()

    @property
    def first(self):
        return self.invoices[0]

    def numbers(self):
        self.env.flush_all()
        self.env.invalidate_all()
        item = self.item
        return item.qty_delivered, item.qty_invoiced, item.qty_to_invoice

    def get_day(self, letter):
        return self.day - timedelta(days="cba".index(letter.lower()))

    def write_on_order(self, hours, day):
        return self.write_hours(
            hours, date=day, task_id=self.task.id, project_id=self.task.project_id.id
        )

    def do(self, step, plain):
        name, __, value = step.replace(":", "=").partition("=")
        if step in ("on", "off"):
            self.company.pan_invoice_approved = not plain and step == "on"
        elif name in ("invoice", "draft"):
            self.do_invoice(name, value, plain)
        elif name == "credit":
            number, __, quantity = value.rpartition("=")
            self.credit(self.invoices[int(number or 0)], float(quantity))
        elif name == "modify":
            self.do_modify(self.invoices[int(value or 0)])
        elif name in ("cancel", "repost", "remove"):
            invoice = self.invoices[int(value or 0)]
            if name == "remove":
                invoice.unlink()
                return
            invoice.button_draft()
            invoice.button_cancel() if name == "cancel" else invoice.action_post()
        elif name == "approve" and not plain:
            self.approve(self.entries[value])
        elif name == "open" and not plain:
            self.reopen(self.entries[value])
        elif name == "redo" and not plain:
            self.reopen(self.entries[value])
            self.approve(self.entries[value])
        elif name == "change":
            letter, __, hours = value.partition("=")
            self.entries[letter].unit_amount = float(hours)
        elif step[0].lower() in "abc" and name not in ("approve", "open", "redo"):
            line = self.write_on_order(float(step[1:]), self.get_day(step[0]))
            self.entries[step[0]] = line
            if step[0].islower() and not plain:
                self.approve(line)

    def do_modify(self, invoice):
        """A credit note for all of it, and a new invoice instead."""
        before = self.order.invoice_ids
        wizard = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"journal_id": invoice.journal_id.id})
        )
        wizard.modify_moves()
        made = (self.order.invoice_ids - before).filtered(
            lambda move: move.move_type == "out_invoice"
        )
        made.action_post()
        self.invoices.append(made)

    def do_invoice(self, name, value, plain):
        """With the wizard, for the period of a letter or for this quantity."""
        day = value.isalpha() and self.get_day(value)
        before = self.order.invoice_ids
        waiting = self.item.timesheet_ids.filtered(
            lambda line: line.pan_approval_state == "open"
        )
        linked = {line: line.timesheet_invoice_id for line in waiting}
        wizard = self.env["sale.advance.payment.inv"].with_context(
            active_ids=self.order.ids, active_model="sale.order"
        )
        wizard = wizard.create(
            {
                "advance_payment_method": "delivered",
                "date_start_invoice_timesheet": day,
                "date_end_invoice_timesheet": day,
            }
        )
        try:
            with self.env.cr.savepoint():
                wizard.create_invoices()
        except UserError:
            return  # nothing to invoice
        invoice = self.order.invoice_ids - before
        self.invoices.append(invoice)
        if value and not day:
            invoice.invoice_line_ids.quantity = float(value)
        if name == "invoice":
            invoice.action_post()
        if self.company.pan_invoice_approved:
            for line, move in linked.items():
                self.assertEqual(line.timesheet_invoice_id, move)

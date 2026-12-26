# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from .common import SaleCase

# The table of docs/DESIGN.md. What happens, and then delivered, invoiced and to invoice. A letter is an entry that is
# approved, with its hours; a letter of OPEN is one that nobody approved.
#
# With open hours around, that plain Odoo in the second run does not have: the numbers of both are these.
AS_ODOO = {
    "invoice": ("a8 invoice", (8, 8, 0)),
    "the rest later": ("a8 invoice b4", (12, 8, 4)),
    "the rest invoiced": ("a8 invoice b4 invoice", (12, 12, 0)),
    "raised by hand": ("a8 invoice=10", (8, 10, -2)),
    "raised by hand, new hours": ("a8 invoice=10 b1", (9, 10, -1)),
    "raised by hand, new hours invoiced": ("a8 invoice=10 b1 invoice", (9, 11, -2)),
    "raised by hand, what is too much": ("a8 invoice=10 invoice", (8, 8, 0)),
    "lowered by hand": ("a8 invoice=5", (8, 5, 3)),
    "lowered by hand, the rest": ("a8 invoice=5 invoice", (8, 8, 0)),
    "partial credit": ("a8 invoice credit=2", (8, 6, 2)),
    "partial credit, new hours": ("a8 invoice credit=2 b4", (12, 6, 6)),
    "partial credit, all invoiced": ("a8 invoice credit=2 b4 invoice", (12, 12, 0)),
    "partial credit, a period": ("a8 invoice credit=2 b4 invoice:b", (12, 10, 2)),
    "full credit": ("a8 invoice credit=8", (8, 0, 8)),
    "full credit, invoiced again": ("a8 invoice credit=8 invoice", (8, 8, 0)),
    "cancel": ("a8 invoice cancel", (8, 0, 8)),
    "cancel and repost": ("a8 invoice cancel repost", (8, 8, 0)),
    "cancel, another, repost": ("a8 invoice cancel invoice repost", (8, 16, -8)),
    "the same, new hours": ("a8 invoice cancel invoice repost b4", (12, 16, -4)),
    "the same, new hours invoiced": (
        "a8 invoice cancel invoice repost b4 invoice",
        (12, 20, -8),
    ),
    "the same, what is too much": (
        "a8 invoice cancel invoice repost invoice",
        (8, 8, 0),
    ),
    "a period": ("a8 b4 invoice:b", (12, 4, 8)),
    "a period without hours": ("a8 b4 invoice:c", (12, 0, 12)),
    "both periods": ("a8 b4 invoice:b invoice:a", (12, 12, 0)),
    "correction below zero": ("a8 invoice b-3", (5, 8, -3)),
    "correction credited": ("a8 invoice b-3 invoice", (5, 5, 0)),
    "correction and new hours": ("a8 invoice b-3 c1", (6, 8, -2)),
    "draft removed": ("a8 draft remove", (8, 0, 8)),
}
# Hours that were invoiced while they are open: they exist up to what they were invoiced for. "on" turns the option on,
# "open" opens hours again. The last numbers are of plain Odoo, where all of these hours count.
INVOICED = {
    "option on later": ("A8 invoice on", (8, 8, 0), (8, 8, 0)),
    "option on later, new hours": ("A8 invoice on b4", (12, 8, 4), (12, 8, 4)),
    "option on later, new open hours": ("A8 invoice on B4", (8, 8, 0), (12, 8, 4)),
    "option on, raised by hand": ("A8 invoice=10 on", (8, 10, -2), (8, 10, -2)),
    "option on, lowered by hand": ("A8 invoice=5 on", (5, 5, 0), (8, 5, 3)),
    "option on, lowered, nothing to invoice": (
        "A8 invoice=5 on invoice",
        (5, 5, 0),
        (8, 8, 0),
    ),
    "option on after a partial credit": (
        "A8 invoice credit=2 on",
        (6, 6, 0),
        (8, 6, 2),
    ),
    "the same, new hours": ("A8 invoice credit=2 on b4", (10, 6, 4), (12, 6, 6)),
    "the same, new hours invoiced": (
        "A8 invoice credit=2 on b4 invoice",
        (10, 10, 0),
        (12, 12, 0),
    ),
    "the same, a period": (
        "A8 invoice credit=2 on b4 invoice:b",
        (10, 10, 0),
        (12, 10, 2),
    ),
    "the same, approved after all": (
        "A8 invoice credit=2 on b4 invoice approve:A",
        (12, 10, 2),
        (12, 12, 0),
    ),
    "option on after a full credit": ("A8 invoice credit=8 on", (0, 0, 0), (8, 0, 8)),
    "option on, cancel": ("A8 invoice on cancel", (0, 0, 0), (8, 0, 8)),
    "option on, cancel and repost": (
        "A8 invoice on cancel repost",
        (8, 8, 0),
        (8, 8, 0),
    ),
    "option on and off": ("A8 a2 invoice on off B4", (14, 10, 4), (14, 10, 4)),
    "opened after cancel": ("on a8 invoice cancel open:a", (0, 0, 0), (8, 0, 8)),
    "opened, reposted": ("on a8 invoice cancel open:a repost", (8, 8, 0), (8, 8, 0)),
    "opened and changed, reposted": (
        "on a8 invoice cancel open:a change:a=12 repost",
        (8, 8, 0),
        (12, 8, 4),
    ),
    "the same, approved": (
        "on a8 invoice cancel open:a change:a=12 repost approve:a",
        (12, 8, 4),
        (12, 8, 4),
    ),
    # Odoo has the link still, and finds nothing in the period; the order says 4.
    "the same, invoiced by period": (
        "on a8 invoice cancel open:a change:a=12 repost approve:a invoice:a",
        (12, 12, 0),
        (12, 8, 4),
    ),
    "opened, reposted, new hours by period": (
        "on a8 invoice cancel open:a repost b4 invoice:b",
        (12, 12, 0),
        (12, 12, 0),
    ),
    "credit, cancel, opened, reposted": (
        "on a8 invoice credit=2 cancel open:a repost",
        (6, 6, 0),
        (8, 6, 2),
    ),
}


@tagged("post_install", "-at_install")
class TestRule(SaleCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        (cls.one | cls.two).unlink()

    def play(self, steps, plain, noise=False):
        """Do this on a new order, in plain Odoo or with the option on. Returns its numbers."""
        self.company.pan_invoice_approved = not plain and "on" not in steps.split()
        self.order = self.order.copy()
        self.order.action_confirm()
        self.item = self.order.order_line
        self.task = self.item.task_id
        self.entries, self.first = {}, self.env["account.move"]
        for step in steps.split():
            if noise:
                self.write_on_order(5, self.get_day("b"))
            self.do(step, plain)
        if noise:
            self.write_on_order(5, self.day)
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
            self.credit(self.first, float(value))
        elif name == "cancel":
            self.first.button_draft()
            self.first.button_cancel()
        elif name == "repost":
            self.first.button_draft()
            self.first.action_post()
        elif name == "remove":
            self.first.unlink()
        elif name == "approve" and not plain:
            self.approve(self.entries[value])
        elif name == "open" and not plain:
            self.reopen(self.entries[value])
        elif name == "change":
            letter, __, hours = value.partition("=")
            self.entries[letter].unit_amount = float(hours)
        elif step[0].lower() in "abc" and name not in ("approve", "open"):
            line = self.write_on_order(float(step[1:]), self.get_day(step[0]))
            self.entries[step[0]] = line
            if step[0].islower() and not plain:
                self.approve(line)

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
        self.first = self.first or invoice
        if value and not day:
            invoice.invoice_line_ids.quantity = float(value)
        if name == "invoice":
            invoice.action_post()
        if self.company.pan_invoice_approved:
            for line, move in linked.items():
                self.assertEqual(line.timesheet_invoice_id, move)

    def test_as_odoo(self):
        """I17: the option behaves as plain Odoo without the open hours."""
        for name, (steps, numbers) in AS_ODOO.items():
            with self.subTest(name=name, steps=steps):
                self.assertEqual(self.play(steps, plain=True), numbers, "plain Odoo")
                self.assertEqual(self.play(steps, plain=False, noise=True), numbers)

    def test_invoiced_before(self):
        """I18: hours that were invoiced and are open count up to what they were invoiced for, and never more."""
        for name, (steps, numbers, plain) in INVOICED.items():
            with self.subTest(name=name, steps=steps):
                self.assertEqual(self.play(steps, plain=True), plain, "plain Odoo")
                self.assertEqual(self.play(steps, plain=False), numbers)

    def test_reopen(self):
        """I19: hours stay approved only for an invoice that is made of them."""
        for name, steps, letter, refused in (
            ("invoiced", "a8 invoice", "a", True),
            ("raised by hand, new hours", "a8 invoice=10 b3", "b", False),
            ("raised by hand, its own", "a8 invoice=10 b3", "a", True),
            (
                "double invoice, new hours",
                "a8 invoice cancel invoice repost b4",
                "b",
                False,
            ),
            ("partial credit, its own", "a8 invoice credit=2", "a", True),
            ("partial credit, new hours", "a8 invoice credit=2 b4", "b", False),
            ("partial credit, enough without", "a8 b2 invoice credit=2", "b", False),
            ("the same, too much", "a8 b2 invoice credit=2", "a", True),
            ("full credit", "a8 invoice credit=8", "a", False),
            ("cancel", "a8 invoice cancel", "a", False),
            ("rest invoiced and cancelled", "a8 invoice credit=2 invoice", "a", True),
        ):
            with self.subTest(name=name):
                self.play(steps, plain=False)
                line = self.entries[letter]
                self.assertEqual(
                    line._pan_get_lock_reasons(),
                    {line.id: "Invoiced" if refused else "Approved"},
                )
                if refused:
                    with self.assertRaises(UserError), self.env.cr.savepoint():
                        self.reopen(line)
                else:
                    self.reopen(line)
                    self.assertEqual(line.pan_approval_state, "open")

    def test_installed_later(self):
        """I18: a partial credit note from before the installation."""
        from odoo.addons.pan_timesheets_sale.hooks import post_init_hook

        self.play("A8 invoice credit=2", plain=True)
        self.assertTrue(self.entries["A"].pan_earlier_invoice_ids)
        self.entries["A"].sudo().pan_earlier_invoice_ids = False
        post_init_hook(self.env)
        self.assertEqual(self.entries["A"].pan_earlier_invoice_ids, self.first)
        self.company.pan_invoice_approved = True
        self.env.flush_all()
        self.assertEqual((self.item.qty_delivered, self.item.qty_to_invoice), (6, 0))

    def test_other_products(self):
        """I20: hours on what is delivered by hand or by milestone are only hours."""
        self.company.pan_invoice_approved = True
        for policy in ("delivered_manual", "delivered_milestones"):
            with self.subTest(policy=policy):
                product = self.item.product_id.copy({"service_policy": policy})
                order = self.order.copy({"order_line": False})
                order.order_line = [
                    (0, 0, {"product_id": product.id, "product_uom_qty": 5})
                ]
                order.action_confirm()
                item = order.order_line
                item.qty_delivered_method = item.qty_delivered_method
                line = self.write_hours(8, so_line=item.id, is_so_line_edited=True)
                self.assertEqual(line.so_line, item)
                self.assertEqual(order.pan_to_approve, 0)
                item.qty_delivered = 3
                order._create_invoices()
                self.assertEqual(item.qty_invoiced, 3)
                self.approve(line)
                self.assertEqual(line._pan_get_lock_reasons(), {line.id: "Approved"})
                self.reopen(line)
                self.assertEqual(line.pan_approval_state, "open")

    def test_other_item(self):
        """I21: hours that move to another order while their invoice is cancelled are new there: not invoiced before
        somebody approves them, and to invoice after that."""
        self.play("A8 invoice on", plain=False)
        line, item, invoice = self.entries["A"], self.item, self.first
        other = self.order.copy()
        other.action_confirm()
        invoice.button_draft()
        invoice.button_cancel()
        self.task.sale_line_id = other.order_line
        self.env.flush_all()
        self.assertEqual(line.so_line, other.order_line)
        self.assertFalse(line.timesheet_invoice_id)
        invoice.button_draft()
        invoice.action_post()
        self.env.invalidate_all()
        self.assertEqual((other.order_line.qty_delivered, other.pan_to_approve), (0, 8))
        self.assertEqual((item.qty_delivered, item.qty_invoiced), (0, 8))
        self.approve(line)
        self.assertEqual(other.order_line.qty_to_invoice, 8)
        self.order = other
        self.item = other.order_line
        self.do("invoice", False)
        self.assertEqual(other.order_line.qty_invoiced, 8)
        self.assertIn(line.timesheet_invoice_id, other.invoice_ids)

    def test_to_approve(self):
        """I22: hours of an invoice that was cancelled wait for approval again."""
        self.play("A8 invoice on", plain=False)
        self.assertEqual(self.order.pan_to_approve, 0)
        self.do("cancel", False)
        self.order.invalidate_recordset()
        self.assertEqual(self.order.pan_to_approve, 8)

    def test_accountant(self):
        """What hours were invoiced before is not for the employee, and reading them still works."""
        user = new_test_user(
            self.env, "rule_user", groups="hr_timesheet.group_hr_timesheet_approver"
        )
        self.play("a8 invoice credit=2", plain=False)
        line = self.entries["a"].with_user(user)
        self.assertNotIn("pan_earlier_invoice_ids", line.read()[0])

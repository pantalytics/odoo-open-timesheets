# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import SaleCase


@tagged("post_install", "-at_install")
class TestMerge(SaleCase):
    def merge(self, lines):
        action = lines.action_pan_merge()
        self.env[action["res_model"]].browse(action["res_id"]).action_merge()

    def test_same_order(self):
        """G23: delivered stays what it was."""
        self.merge(self.one | self.two)
        self.assertEqual(self.item.qty_delivered, 8)
        [line] = (self.one | self.two).exists()
        self.assertEqual(line.so_line, self.item)

    def test_invoiced(self):
        """G23: not while on an invoice, and not after it was cancelled."""
        invoice = self.order._create_invoices()
        with self.assertRaisesRegex(UserError, "Invoiced"), self.env.cr.savepoint():
            self.merge(self.one | self.two)
        invoice.action_post()
        with self.assertRaisesRegex(UserError, "Invoiced"), self.env.cr.savepoint():
            self.merge(self.one | self.two)
        invoice.button_cancel()
        with self.assertRaisesRegex(UserError, "Invoiced"), self.env.cr.savepoint():
            self.merge(self.one | self.two)

    def test_order_item_by_hand(self):
        """G23: an order item that somebody chose is not lost."""
        self.one.write({"so_line": False, "is_so_line_edited": True})
        with self.assertRaisesRegex(UserError, "differ in"), self.env.cr.savepoint():
            self.merge(self.one | self.two)

# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from ..hooks import uninstall_hook
from .common import SaleCase


@tagged("post_install", "-at_install")
class TestSale(SaleCase):
    def test_off(self):
        """I01"""
        self.assertEqual(self.item.qty_delivered, 8)
        invoice = self.order._create_invoices()
        self.assertEqual((self.one | self.two).timesheet_invoice_id, invoice)

    def test_only_approved(self):
        """I02, I03: the approved hours, and the rest on the next invoice."""
        self.company.pan_invoice_approved = True
        self.assertEqual(self.item.qty_delivered, 0)
        self.approve(self.one)
        self.assertEqual(self.item.qty_delivered, 3)
        invoice = self.order._create_invoices()
        self.assertEqual(invoice.invoice_line_ids.quantity, 3)
        self.assertEqual(self.one.timesheet_invoice_id, invoice)
        self.assertFalse(self.two.timesheet_invoice_id)
        invoice.action_post()
        self.assertEqual(self.item.qty_to_invoice, 0)
        self.approve(self.two)
        self.assertEqual(self.item.qty_to_invoice, 5)
        second = self.order._create_invoices()
        self.assertEqual(second.invoice_line_ids.quantity, 5)
        self.assertEqual(self.two.timesheet_invoice_id, second)
        self.assertEqual(self.one.timesheet_invoice_id, invoice)

    def test_period(self):
        """I02: with a period in the invoice wizard too."""
        self.company.pan_invoice_approved = True
        self.approve(self.one)
        wizard = (
            self.env["sale.advance.payment.inv"]
            .with_context(active_ids=self.order.ids, active_model="sale.order")
            .create(
                {
                    "advance_payment_method": "delivered",
                    "date_start_invoice_timesheet": self.day,
                    "date_end_invoice_timesheet": self.day,
                }
            )
        )
        wizard.create_invoices()
        self.assertEqual(self.order.invoice_ids.invoice_line_ids.quantity, 3)
        self.assertFalse(self.two.timesheet_invoice_id)

    def test_turned_on_later(self):
        """I04: what was invoiced before keeps counting."""
        invoice = self.order._create_invoices()
        invoice.action_post()
        self.company.pan_invoice_approved = True
        self.assertEqual(self.item.qty_delivered, 8)
        self.assertEqual(self.item.qty_to_invoice, 0)
        self.write_hours(2)
        self.assertEqual(self.item.qty_to_invoice, 0)

    def test_reopen_invoiced(self):
        """I05"""
        self.company.pan_invoice_approved = True
        self.approve(self.one)
        invoice = self.order._create_invoices()
        with self.assertRaises(UserError), self.env.cr.savepoint():
            self.reopen(self.one)
        invoice.button_cancel()
        self.reopen(self.one)
        self.assertEqual(self.item.qty_delivered, 0)

    def test_reopen_week_with_invoice(self):
        """A14: forgotten hours are added next to those on the invoice, which stay approved."""
        self.company.pan_invoice_approved = True
        Week = self.env["pan.timesheet.week"].with_user(self.boss)
        Employee = self.employee_user
        week = Week.get_week(Employee.id, str(self.day))
        self.approve(self.one)
        self.order._create_invoices()
        waiting = Week.get_week(Employee.id, str(self.day))
        people = [{"id": Employee.id, "seen": waiting["seen"]}]
        self.assertFalse(Week.approve_week(week["first"], people)["changed"])
        with self.assertRaises(UserError), self.env.cr.savepoint():
            self.write_hours(1)
        self.assertTrue(Week.get_week(Employee.id, str(self.day))["can_reopen"])
        Week.reopen_week(str(self.day), Employee.id)
        self.assertEqual(self.one.pan_approval_state, "approved")
        self.assertEqual(self.two.pan_approval_state, "open")
        self.write_hours(1)
        self.assertFalse(Week.get_week(Employee.id, str(self.day))["can_reopen"])

    def test_reopen_invoiced_week(self):
        """A22: when nothing can be opened the week stays as it is; when a part can, that is opened, and the week can
        be approved again."""
        self.company.pan_invoice_approved = True
        Week = self.env["pan.timesheet.week"].with_user(self.boss)
        employee, day = self.employee_user, str(self.day)

        def approve():
            week = Week.get_week(employee.id, day)
            people = [{"id": employee.id, "seen": week["seen"]}]
            self.assertEqual(Week.approve_week(day, people)["approved"], 1)

        approve()
        self.order._create_invoices()
        self.assertEqual(
            Week.reopen_week(day, employee.id), {"opened": False, "kept": 2}
        )
        week = Week.get_week(employee.id, day)
        self.assertEqual((week["state"], week["waiting"]), ("approved", False))

        self.two.sudo().timesheet_invoice_id = False
        self.two.sudo().pan_earlier_invoice_ids = False
        self.assertEqual(
            Week.reopen_week(day, employee.id), {"opened": True, "kept": 1}
        )
        self.two.with_user(self.boss).sudo().unlink()
        week = Week.get_week(employee.id, day)
        self.assertEqual((week["state"], week["waiting"]), ("partly", True))
        approve()
        self.assertEqual(Week.get_week(employee.id, day)["state"], "approved")

    def test_nothing_to_invoice(self):
        """I23: who creates an invoice hears that hours wait for approval, and Odoo's own words when none do."""
        self.company.pan_invoice_approved = True
        wizard = (
            self.env["sale.advance.payment.inv"]
            .with_context(active_ids=self.order.ids, active_model="sale.order")
            .create({"advance_payment_method": "delivered"})
        )
        with self.assertRaises(UserError) as refused, self.env.cr.savepoint():
            wizard.create_invoices()
        self.assertEqual(
            str(refused.exception),
            "There is nothing to invoice yet. Hours to approve: 8:00",
        )
        (self.one | self.two).unlink()
        with self.assertRaises(UserError) as refused, self.env.cr.savepoint():
            wizard.create_invoices()
        self.assertIn("No items are available to invoice", str(refused.exception))

    def test_credit_before_the_option(self):
        """I08: a credit note for a part, and then only approved hours: nothing is credited twice."""
        invoice = self.order._create_invoices()
        invoice.action_post()
        self.credit(invoice, 2)
        self.assertEqual(self.item.qty_to_invoice, 2)
        self.company.pan_invoice_approved = True
        self.assertEqual((self.item.qty_invoiced, self.item.qty_to_invoice), (6, 0))
        self.approve(self.one)
        self.assertEqual(self.item.qty_to_invoice, 0)
        self.approve(self.two)
        self.assertEqual(self.item.qty_to_invoice, 2)

    def test_credit_and_reopen(self):
        """I09: approved hours that the rest of the invoice counts on are not opened."""
        self.company.pan_invoice_approved = True
        self.approve(self.one | self.two)
        invoice = self.order._create_invoices()
        invoice.action_post()
        self.credit(invoice, 2)
        self.assertFalse(self.one.timesheet_invoice_id)
        with self.assertRaises(UserError) as refused, self.env.cr.savepoint():
            self.reopen(self.one | self.two)
        self.assertIn(invoice.name, str(refused.exception))
        self.assertEqual(self.item.qty_to_invoice, 2)
        rest = self.item.invoice_lines.move_id.filtered(
            lambda move: move.move_type == "out_refund"
        )
        rest.button_draft()
        rest.invoice_line_ids.quantity = 8
        rest.action_post()
        self.reopen(self.one | self.two)
        self.assertEqual((self.item.qty_invoiced, self.item.qty_to_invoice), (0, 0))

    def test_uninstall(self):
        """X10: without this module all hours are delivered again."""
        self.company.pan_invoice_approved = True
        self.approve(self.one)
        self.assertEqual(self.stored_delivered(), 3)
        uninstall_hook(self.env)
        self.assertEqual(self.stored_delivered(), 8)

    def stored_delivered(self):
        """What is in the table, which is all that is left of us after the uninstallation."""
        self.item.flush_recordset()
        self.env.cr.execute(
            "SELECT qty_delivered FROM sale_order_line WHERE id = %s", [self.item.id]
        )
        return self.env.cr.fetchone()[0]

    def test_to_approve(self):
        """I10: the order says which hours wait."""
        self.assertEqual(self.order.pan_to_approve, 0)
        self.company.pan_invoice_approved = True
        self.approve(self.one)
        self.order.invalidate_recordset()
        self.assertEqual(self.order.pan_to_approve, 5)
        found = self.one.search(self.order.action_pan_to_approve()["domain"])
        self.assertEqual(found, self.two)

    def test_to_approve_for_sales(self):
        """I15: a salesperson sees the number, and a link only when these hours are for them to read."""
        self.company.pan_invoice_approved = True
        SELLER = "sales_team.group_sale_salesman_all_leads"
        for name, groups, can_open in (
            ("none", SELLER, False),
            ("own", f"{SELLER},hr_timesheet.group_hr_timesheet_user", False),
            ("all", f"{SELLER},hr_timesheet.group_hr_timesheet_approver", True),
        ):
            user = new_test_user(self.env, f"to_approve_{name}", groups=groups)
            order = self.order.with_user(user)
            order.invalidate_recordset()
            with self.subTest(name=name):
                self.assertEqual(order.pan_to_approve, 8)
                self.assertEqual(order.pan_can_open_to_approve, can_open)
                arch = order.get_view(view_type="form")["arch"]
                self.assertIn("pan_can_open_to_approve", arch)
                if can_open:
                    # Without rights on projects, which Odoo's own button needs.
                    self.assertFalse(user.has_group("project.group_project_user"))
                    action = order.action_pan_to_approve()
                    found = self.one.with_user(user).search(action["domain"])
                    self.assertEqual(found, self.one | self.two)

    def test_lock_reason(self):
        """I16: invoiced hours say so, approved or not."""
        self.approve(self.one)
        lines = self.one | self.two
        self.assertEqual(lines._pan_get_lock_reasons(), {self.one.id: "Approved"})
        self.order._create_invoices()
        self.assertEqual(
            lines._pan_get_lock_reasons(),
            {self.one.id: "Invoiced", self.two.id: "Invoiced"},
        )

    def test_other_item(self):
        """I06: Sales moves approved hours to another item, an employee does not."""
        self.approve(self.one)
        other = self.item.copy({"order_id": self.order.id})
        seller = new_test_user(
            self.env,
            "sale_seller",
            groups="sales_team.group_sale_salesman_all_leads,hr_timesheet.group_hr_timesheet_approver",
        )
        values = {"so_line": other.id, "is_so_line_edited": True}
        with self.assertRaises(UserError), self.env.cr.savepoint():
            self.one.with_user(self.boss).write(values)
        self.one.with_user(seller).write(values)
        self.assertEqual(self.one.so_line, other)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            self.one.with_user(seller).unit_amount = 9

    def test_other_company(self):
        """I07"""
        self.company_data_2["company"].pan_invoice_approved = True
        self.assertEqual(self.item.qty_delivered, 8)

    def test_fixed_price(self):
        """What is not invoiced on hours still shows what was worked."""
        self.item.product_id.service_policy = "ordered_prepaid"
        self.company.pan_invoice_approved = True
        self.assertEqual(self.item.qty_delivered, 8)

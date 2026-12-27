# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import SaleCase

USER = "hr_timesheet.group_hr_timesheet_user"
SELLER = "sales_team.group_sale_salesman_all_leads"


@tagged("post_install", "-at_install")
class TestMoney(SaleCase):
    """Nobody gets hours invoiced that nobody approved."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.pan_invoice_approved = True
        cls.worker = new_test_user(cls.env, "money_worker", groups=USER)
        cls.employee_user.user_id = cls.worker
        (cls.one | cls.two).user_id = cls.worker
        cls.task.project_id.privacy_visibility = "employees"
        cls.Line = cls.env["account.analytic.line"]
        cls.seller = new_test_user(cls.env, "money_seller", groups=SELLER)
        cls.all_rights = new_test_user(
            cls.env,
            "money_all",
            groups=f"hr_timesheet.group_timesheet_manager,{SELLER},account.group_account_manager",
        )

    def invoice(self, post=True):
        before = self.order.invoice_ids
        self.order._create_invoices()
        invoice = self.order.invoice_ids - before
        if post:
            invoice.action_post()
        return invoice

    def numbers(self):
        self.env.flush_all()
        self.env.invalidate_all()
        item = self.item
        return item.qty_delivered, item.qty_invoiced, item.qty_to_invoice

    def test_link_by_hand(self):
        """I11: nobody links hours to an invoice, not over RPC and not with a default in the context."""
        self.approve(self.one)
        invoice = self.invoice()
        link = {"timesheet_invoice_id": invoice.id}
        values = {
            "project_id": self.task.project_id.id,
            "task_id": self.task.id,
            "date": self.day,
            "unit_amount": 7,
        }
        default = {"default_timesheet_invoice_id": invoice.id}
        for user in (self.worker, self.boss, self.all_rights):
            Line = self.Line.with_user(user)
            two = Line.browse(self.two.id)
            people = {"employee_id": self.employee_user.id}
            for name, attempt in (
                ("write", lambda two=two: two.write(link)),
                ("web", lambda two=two: two.web_save(link, {})),
                (
                    "create",
                    lambda Line=Line: Line.create({**values, **people, **link}),
                ),
                (
                    "context",
                    lambda Line=Line: Line.with_context(**default).create(
                        {**values, **people}
                    ),
                ),
                (
                    "task",
                    lambda user=user: self.task.with_user(user).write(
                        {"timesheet_ids": [(1, self.two.id, link)]}
                    ),
                ),
            ):
                with (
                    self.subTest(user=user.login, name=name),
                    self.assertRaises(AccessError),
                    self.env.cr.savepoint(),
                ):
                    attempt()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            self.Line.sudo().with_context(**default).create(
                {**values, "employee_id": self.employee_user.id}
            )
        earlier = {"pan_earlier_invoice_ids": [(4, invoice.id)]}
        for user in (self.worker, self.boss, self.all_rights):
            Line = self.Line.with_user(user)
            for attempt in (
                lambda Line=Line: Line.browse(self.two.id).write(earlier),
                lambda Line=Line: Line.create(
                    {**values, "employee_id": self.employee_user.id, **earlier}
                ),
            ):
                with (
                    self.subTest(earlier=user.login),
                    self.assertRaises(AccessError),
                    self.env.cr.savepoint(),
                ):
                    attempt()
        self.assertEqual(self.numbers(), (3, 3, 0))

    def test_other_fields_by_hand(self):
        """I12: what Odoo only makes read-only on the screen gives nobody unapproved hours on an invoice, or hides
        them from the order."""
        other = self.order.copy()
        other.action_confirm()
        two = self.Line.with_user(self.worker).browse(self.two.id)
        for values in (
            {"timesheet_invoice_type": "billable_fixed"},
            {"order_id": other.id},
            {"order_id": False},
            {"is_so_line_edited": True},
            {"so_line": self.item.id, "is_so_line_edited": True},
            {"company_id": self.company_data_2["company"].id},
            {"amount": -1},
        ):
            with self.subTest(values=values), self.env.cr.savepoint() as savepoint:
                try:
                    two.write(values)
                except UserError:
                    savepoint.rollback()
                    continue
                self.assertEqual(self.numbers(), (0, 0, 0))
                self.assertEqual(self.order.pan_to_approve, 8)
                savepoint.rollback()
                self.env.invalidate_all()
        self.approve(self.two)
        for values in (
            {"so_line": other.order_line.id},
            {"so_line": False},
            {"employee_id": self.employee_manager.id},
            {"project_id": False},
            {"timesheet_invoice_type": "non_billable"},
            {"order_id": other.id},
        ):
            with (
                self.subTest(approved=values),
                self.assertRaises(UserError),
                self.env.cr.savepoint(),
            ):
                two.write(values)
        self.assertEqual(self.numbers(), (5, 0, 5))

    def test_cancel_and_post_again(self):
        """I13: hours that were opened while their invoice was cancelled are not billed when it is posted after all."""
        self.approve(self.one | self.two)
        invoice = self.invoice()
        self.assertEqual(self.numbers(), (8, 8, 0))
        invoice.button_draft()
        invoice.button_cancel()
        self.reopen(self.one | self.two)
        self.assertFalse((self.one | self.two).timesheet_invoice_id)
        self.assertEqual((self.one | self.two).so_line, self.item)
        self.two.with_user(self.worker).unit_amount = 9
        self.assertEqual(self.numbers(), (0, 0, 0))
        invoice.button_draft()
        invoice.action_post()
        # Never below what was invoiced, and nothing more to invoice.
        self.assertEqual(self.numbers(), (8, 8, 0))
        self.approve(self.one | self.two)
        self.assertEqual(self.numbers(), (12, 8, 4))
        # With a period too: Odoo adds up all hours without an invoice there.
        self.period_invoice()
        self.assertEqual(self.numbers(), (12, 12, 0))
        self.assertEqual(
            sum(self.order.invoice_ids.invoice_line_ids.mapped("quantity")), 12
        )

    def period_invoice(self):
        self.env["sale.advance.payment.inv"].with_context(
            active_ids=self.order.ids, active_model="sale.order"
        ).create(
            {
                "advance_payment_method": "delivered",
                "date_start_invoice_timesheet": self.day,
                "date_end_invoice_timesheet": self.day,
            }
        ).create_invoices()

    def test_changed_without_reopening(self):
        """I13: the same for hours from before the option, that were never approved."""
        self.company.pan_invoice_approved = False
        invoice = self.invoice()
        self.company.pan_invoice_approved = True
        invoice.button_draft()
        invoice.button_cancel()
        self.two.with_user(self.worker).unit_amount = 9
        invoice.button_draft()
        invoice.action_post()
        self.assertEqual(self.numbers(), (8, 8, 0))

    def test_cancel_with_credit_note(self):
        """I14: with a credit note for a part of it."""
        self.approve(self.one | self.two)
        invoice = self.invoice()
        self.credit(invoice, 2)
        self.assertEqual(self.numbers(), (8, 6, 2))
        with self.assertRaises(UserError), self.env.cr.savepoint():
            self.reopen(self.one | self.two)
        invoice.button_draft()
        invoice.button_cancel()
        self.reopen(self.one | self.two)
        self.two.with_user(self.worker).unit_amount = 9
        invoice.button_draft()
        invoice.action_post()
        self.assertEqual(self.numbers(), (6, 6, 0))
        self.approve(self.one)
        self.assertEqual(self.numbers(), (6, 6, 0))
        self.approve(self.two)
        self.assertEqual(self.numbers(), (12, 6, 6))

    def test_timer_after_another_item(self):
        """I26: somebody moved the first entry to another order; what comes after is of the task's own."""
        (self.one | self.two).unlink()
        other = self.order.copy()
        other.action_confirm()
        Timer = self.env["pan.timesheet.timer"].with_user(self.worker)
        for hours in (2, 3):
            started = Timer.start_timer(self.task.project_id.id, self.task.id)
            Timer.stop_timer(started["timer"]["id"], hours)
            made = self.env["account.analytic.line"].search(
                [("task_id", "=", self.task.id), ("name", "=", "/")], order="id"
            )
            if hours == 2:
                entry = made[-1]
                entry.write({"so_line": other.order_line.id, "is_so_line_edited": True})
        self.assertEqual((entry.so_line, entry.unit_amount), (other.order_line, 2))
        self.assertEqual((made[-1].so_line, made[-1].unit_amount), (self.item, 3))

    def test_forgotten_timer_at_uninstall(self):
        """X11: hours nobody knows are never billable hours."""
        from odoo.addons.pan_timesheets.hooks import uninstall_hook

        self.company.pan_invoice_approved = False
        Timer = self.env["pan.timesheet.timer"].sudo()
        Timer.with_user(self.worker).sudo(False).start_timer(
            self.task.project_id.id, self.task.id
        )
        timer = Timer.search([("user_id", "=", self.worker.id)])
        timer.started_on = "2020-01-06 08:00:00"
        with self.assertLogs("odoo.addons.pan_timesheets", "WARNING"):
            uninstall_hook(self.env)
        line = self.task.timesheet_ids - self.one - self.two
        self.assertEqual((line.unit_amount, line.so_line), (0, self.item))
        self.assertIn("2020", line.name)
        self.assertEqual(self.numbers(), (8, 0, 8))

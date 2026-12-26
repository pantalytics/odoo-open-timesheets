# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields
from odoo.addons.sale_timesheet.tests.common import TestCommonSaleTimesheet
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

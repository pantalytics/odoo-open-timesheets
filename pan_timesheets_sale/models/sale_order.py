# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict

from odoo import fields, models
from odoo.fields import Domain

# Not the customer, who reads the order in the portal.
READERS = "sales_team.group_sale_salesman,hr_timesheet.group_hr_timesheet_user"


class SaleOrder(models.Model):
    _inherit = "sale.order"

    pan_to_approve = fields.Float(
        "Hours to Approve",
        compute="_compute_pan_to_approve",
        compute_sudo=True,
        groups=READERS,
    )
    pan_can_open_to_approve = fields.Boolean(
        compute="_compute_pan_can_open_to_approve",
        groups=READERS,
        export_string_translation=False,
    )

    def _pan_to_approve_domain(self):
        """The hours that are not delivered yet because nobody approved them."""
        orders = self.filtered("company_id.pan_invoice_approved")
        return (
            Domain("so_line.order_id", "in", orders.ids)
            & Domain("project_id", "!=", False)
            & Domain("so_line.qty_delivered_method", "=", "timesheet")
            & Domain("so_line.product_id.invoice_policy", "=", "delivery")
            & self.env["account.analytic.line"]._pan_waiting_domain()
        )

    def _compute_pan_to_approve(self):
        hours = defaultdict(float)
        # By the item: the order on an entry is a copy that anybody can write over RPC.
        for item, total in self.env["account.analytic.line"]._read_group(
            self._pan_to_approve_domain(), ["so_line"], ["unit_amount:sum"]
        ):
            hours[item.order_id] += total
        for order in self:
            order.pan_to_approve = hours[order] * order.company_id._pan_unit()["factor"]

    def _compute_pan_can_open_to_approve(self):
        """Whether this user may read all of these hours: a list with some of them would say something else."""
        Line = self.env["account.analytic.line"]
        for order in self:
            domain = order._pan_to_approve_domain()
            order.pan_can_open_to_approve = Line.has_access("read") and (
                Line.search_count(domain) == Line.sudo().search_count(domain)
            )

    def _nothing_to_invoice_error_message(self):
        """Not that the product is set up wrong, when hours wait for their approval."""
        waiting = sum(
            order.pan_to_approve / order.company_id._pan_unit()["factor"]
            for order in self.sudo()
        )
        if waiting <= 0:
            return super()._nothing_to_invoice_error_message()
        return self.env._(
            "There is nothing to invoice yet. Hours to approve: %s",
            self.company_id[:1]._pan_format(waiting),
        )

    def action_pan_to_approve(self):
        """Not from Odoo's button for all hours: that needs rights on projects."""
        self.check_access("read")
        action = self.env["ir.actions.actions"]._for_xml_id(
            "sale_timesheet.timesheet_action_from_sales_order"
        )
        action["domain"] = list(self._pan_to_approve_domain())
        action["context"] = {"is_timesheet": 1, "create": False}
        return action

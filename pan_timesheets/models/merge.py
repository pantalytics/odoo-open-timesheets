# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models
from odoo.exceptions import UserError

from ..tools import fingerprint

# What a merged entry gets from the person who merges, or from its employee, project and task.
FROM_MERGE = {
    "company_id",
    "create_uid",
    "currency_id",
    "employee_id",
    "pan_approved_by_id",
    "partner_id",
    "product_uom_id",
    "project_id",
    "task_id",
    "user_id",
    "write_uid",
}


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    def action_pan_merge(self):
        """Ask how these become one entry."""
        self.check_access("read")
        lines = self.exists()
        lines._pan_check_merge()
        wizard = self.env["pan.timesheet.merge"].create(lines._pan_get_merge_values())
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Merge"),
            "res_model": wizard._name,
            "res_id": wizard.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
        }

    def _pan_get_merge_values(self):
        lines = self.sorted(lambda line: (line.date, line.id))
        # Where most of the time went.
        most = max(lines, key=lambda line: line.unit_amount)
        names = [line.name for line in lines if line.name and line.name != "/"]
        return {
            "line_ids": [(6, 0, lines.ids)],
            "seen": fingerprint(lines),
            "date": lines[-1].date,
            "project_id": most.project_id.id,
            "task_id": most.task_id.id,
            "name": ", ".join(dict.fromkeys(names)),
        }

    def _pan_check_merge(self):
        """Raise when these cannot become one entry."""
        lines = self.sudo()
        if len(lines) < 2:
            raise UserError(self.env._("Select at least two entries to merge."))
        if any(not line.project_id or not line.employee_id for line in lines):
            raise UserError(self.env._("Only timesheets can be merged."))
        if len(lines.employee_id) > 1:
            raise UserError(
                self.env._("Entries of different employees cannot be merged.")
            )
        if any(line.pan_approval_state == "time_off" for line in lines):
            raise UserError(self.env._("Time off cannot be merged."))
        lines._pan_check_open()
        if any(line._is_readonly() for line in lines):
            raise UserError(self.env._("Invoiced entries cannot be merged."))
        for method in ("write", "unlink"):
            self.check_access(method)
        for name in self._pan_get_merge_fields():
            if len({line[name].id for line in lines}) > 1:
                raise UserError(
                    self.env._(
                        "These entries cannot be merged, they differ in: %s",
                        lines._fields[name]._description_string(self.env),
                    )
                )

    @api.model
    def _pan_get_merge_fields(self):
        """What has to be the same: links other modules make, such as to a ticket or an order. One entry has one."""
        ignored = FROM_MERGE | set(self._get_plan_fnames())
        return [
            name
            for name, field in self._fields.items()
            if field.type == "many2one"
            and field.store
            and not field.compute
            and not field.related
            and name not in ignored
        ]

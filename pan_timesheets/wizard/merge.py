# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError

from ..tools import fingerprint


class TimesheetMerge(models.TransientModel):
    """Several open entries of one employee become one, with their hours added up."""

    _name = "pan.timesheet.merge"
    _description = "Merge Timesheets"

    line_ids = fields.Many2many(
        "account.analytic.line", string="Timesheets", readonly=True
    )
    seen = fields.Char(readonly=True)
    employee_id = fields.Many2one(
        "hr.employee", compute="_compute_from_lines", compute_sudo=True
    )
    unit_amount = fields.Float(
        "Time Spent", compute="_compute_from_lines", compute_sudo=True
    )
    date = fields.Date(required=True)
    project_id = fields.Many2one(
        "project.project",
        "Project",
        required=True,
        domain="[('allow_timesheets', '=', True), ('is_template', '=', False)]",
    )
    task_id = fields.Many2one(
        "project.task",
        "Task",
        domain="[('allow_timesheets', '=', True), ('project_id', '=', project_id),"
        " ('has_template_ancestor', '=', False)]",
    )
    name = fields.Char("Description")

    @api.depends("line_ids")
    def _compute_from_lines(self):
        for wizard in self:
            wizard.employee_id = wizard.line_ids.employee_id[:1]
            wizard.unit_amount = sum(wizard.line_ids.mapped("unit_amount"))

    @api.onchange("project_id")
    def _onchange_project_id(self):
        if self.task_id.project_id != self.project_id:
            self.task_id = False

    def action_merge(self):
        """One stays and gets it all, the others go: in one transaction, and only as they were seen."""
        self.ensure_one()
        lines = self.line_ids.exists()
        self.env["pan.timesheet.lock"]._touch(lines.sudo().employee_id)
        # Read after that: of two at the same moment the second starts again with what the first left.
        if not lines or fingerprint(lines) != self.seen:
            raise UserError(
                self.env._("These hours were changed meanwhile. Select them again.")
            )
        lines._pan_check_merge()
        place = (self.project_id, self.task_id)
        same = lines.filtered(lambda line: (line.project_id, line.task_id) == place)
        if not same:
            self.env["pan.timesheet.week"]._check_project(
                self.project_id.id, self.task_id.id
            )
        kept = (same or lines).sorted("id")[0]
        hours = sum(lines.mapped("unit_amount"))
        (lines - kept).unlink()
        values = {
            "date": self.date,
            "name": (self.name or "").strip() or "/",
            "unit_amount": hours,
        }
        if not same:
            values.update(project_id=self.project_id.id, task_id=self.task_id.id)
        kept.write(values)
        return {"type": "ir.actions.client", "tag": "soft_reload"}

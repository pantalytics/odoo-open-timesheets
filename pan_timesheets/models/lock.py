# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class TimesheetLock(models.Model):
    """One row per employee that every change of their hours writes, approving included.

    Of two at the same moment the second gets a serialization error from the database, and Odoo starts it again with
    what the first one left. Without it, hours could be added next to an approval that did not see them.
    """

    _name = "pan.timesheet.lock"
    _description = "Timesheet Lock"
    _log_access = False

    employee_id = fields.Many2one("hr.employee", required=True, ondelete="cascade")
    touched = fields.Integer()

    _employee_uniq = models.Constraint("UNIQUE(employee_id)", "One per employee.")

    @api.model
    def _touch(self, employees):
        # In one order, so that two that need the same rows wait instead of blocking each other.
        for employee_id in sorted(employees.ids):
            self.env.cr.execute(
                """
                INSERT INTO pan_timesheet_lock AS row (employee_id, touched) VALUES (%s, 1)
                ON CONFLICT (employee_id) DO UPDATE SET touched = row.touched + 1
                """,
                [employee_id],
                # The second of two is no error: it is started again.
                log_exceptions=False,
            )

# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models
from odoo.exceptions import UserError


class TimesheetTimer(models.Model):
    """The same timer on a record of another app, such as a ticket.

    A module for such an app adds one many2one to this model, with the name of the one that is on the hours, and names
    it in ``_get_sources``. That record then decides the project and the task. On its form goes
    ``<widget name="pan_source_timer"/>``.
    """

    _inherit = "pan.timesheet.timer"

    @api.model
    def _get_sources(self):
        """What a timer can run on besides a project and a task: ``{model: field}``."""
        return {}

    @api.model
    def _get_source_place(self, source):
        """The project and task of such a record."""
        return source.project_id, source.task_id

    @api.model
    def _check_source(self, source):
        """The record a screen names, when this user may read it."""
        if not source:
            return None
        # It comes from a screen, or from whoever calls this.
        source = source if isinstance(source, dict) else {}
        model, record_id = source.get("model"), source.get("id")
        if model not in list(self._get_sources()) or type(record_id) is not int:
            raise UserError(self.env._("A timer cannot run on this."))
        record = self.env[model].browse(record_id).exists()
        if not record:
            raise UserError(self.env._("This is not there any more."))
        record.check_access("read")
        return record

    @api.model
    def _get_source_values(self, source):
        return {self._get_sources()[source._name]: source.id} if source else {}

    def _get_source(self):
        """The record this timer runs on, or None."""
        self.ensure_one()
        timer = self.sudo()
        for name in self._get_sources().values():
            if timer[name]:
                return timer[name]
        return None

    def _get_source_name(self):
        source = self._get_source()
        return bool(source) and {
            "model": source._name,
            "id": source.id,
            "name": source.display_name,
        }

    def _get_source_project(self):
        """The project it decides, or nothing: then the timer keeps the one it was started on."""
        source = self._get_source()
        return self._get_source_place(source)[0] if source else None

    def _get_line_values(self, day):
        """What more goes on the hours."""
        timer = self.sudo()
        return {name: timer[name].id for name in self._get_sources().values()}

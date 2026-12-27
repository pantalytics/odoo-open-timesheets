# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def uninstall_hook(env):
    """A timer on a ticket goes on without it, on the project and task the ticket had, and names it."""
    for timer in env["pan.timesheet.timer"].sudo().search([("ticket_id", "!=", False)]):
        project, task = timer._get_place()
        timer.write(
            {
                "project_id": project.id,
                "task_id": task.id,
                "name": timer.name or timer.ticket_id.display_name,
            }
        )

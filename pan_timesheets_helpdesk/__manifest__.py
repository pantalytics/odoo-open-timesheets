# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Open Timesheets: Helpdesk",
    "summary": "The timer on a ticket",
    "version": "19.0.1.0.0",
    "category": "Services/Timesheets",
    "author": "Pantalytics B.V.",
    "website": "https://github.com/pantalytics/odoo-open-timesheets",
    "license": "LGPL-3",
    "depends": [
        "helpdesk_mgmt_timesheet",
        "pan_timesheets",
        "pan_timesheets_time_control",
    ],
    "data": ["views/helpdesk_ticket_views.xml"],
    "uninstall_hook": "uninstall_hook",
    "auto_install": ["helpdesk_mgmt_timesheet", "pan_timesheets"],
    "installable": True,
}

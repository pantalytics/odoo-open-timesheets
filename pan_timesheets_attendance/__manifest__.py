# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Open Timesheets: Attendances",
    "summary": "The timer starts at check in and stops at check out",
    "version": "19.0.1.0.0",
    "category": "Services/Timesheets",
    "author": "Pantalytics B.V.",
    "website": "https://github.com/pantalytics/odoo-open-timesheets",
    "license": "LGPL-3",
    "depends": ["hr_attendance", "pan_timesheets"],
    "data": ["views/res_config_settings_views.xml"],
    "auto_install": True,
    "installable": True,
}

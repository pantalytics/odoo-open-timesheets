# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Open Timesheets",
    "summary": "Weekly timesheets with a timer, approval that locks the hours, reminders, and hours against the contract",
    "version": "19.0.1.0.0",
    "category": "Services/Timesheets",
    "author": "Pantalytics B.V.",
    "website": "https://github.com/pantalytics/odoo-open-timesheets",
    "license": "LGPL-3",
    "depends": ["bus", "hr_timesheet", "mail"],
    "data": [
        "security/ir.model.access.csv",
        "security/timesheets_rules.xml",
        "data/ir_cron.xml",
        "data/mail_templates.xml",
        "wizard/approve_views.xml",
        "views/analytic_line_views.xml",
        "views/approval_views.xml",
        "views/hr_employee_views.xml",
        "views/project_task_views.xml",
        "views/res_config_settings_views.xml",
        "report/timesheets_analysis_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": ["pan_timesheets/static/src/**/*"],
        "web.assets_unit_tests": ["pan_timesheets/static/tests/**/*.test.js"],
    },
    "pre_init_hook": "pre_init_hook",
    "uninstall_hook": "uninstall_hook",
    "application": True,
    "installable": True,
}

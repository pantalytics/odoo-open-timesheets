# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Open Timesheets: Sales",
    "summary": "Invoice only the hours that are approved",
    "version": "19.0.1.0.0",
    "category": "Services/Timesheets",
    "author": "Pantalytics B.V.",
    "website": "https://github.com/pantalytics/odoo-open-timesheets",
    "license": "LGPL-3",
    "depends": ["pan_timesheets", "sale_timesheet"],
    "data": [
        "security/ir.model.access.csv",
        "data/tips.xml",
        "views/analytic_line_views.xml",
        "views/res_config_settings_views.xml",
        "views/sale_order_views.xml",
        "views/billing_views.xml",
    ],
    "assets": {
        "web.assets_backend": ["pan_timesheets_sale/static/src/**/*"],
        "web.assets_unit_tests": ["pan_timesheets_sale/static/tests/**/*.test.js"],
    },
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "auto_install": True,
    "installable": True,
}

# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def uninstall_hook(env):
    """What was delivered is stored with only the approved hours: count all of them again, as Odoo does."""
    companies = env["res.company"].sudo().search([("pan_invoice_approved", "=", True)])
    companies.write({"pan_invoice_approved": False})
    env.flush_all()

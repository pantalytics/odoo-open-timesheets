# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def post_init_hook(env):
    """Which hours the invoices with a credit note were made of: Odoo took the link off all of them, also when only a
    part was credited. Those that were there when the invoice was made and have no other."""
    env.flush_all()
    env.cr.execute(
        """
        INSERT INTO pan_timesheet_earlier_invoice (line_id, invoice_id)
        SELECT DISTINCT hours.id, invoice.id
          FROM account_move credit
          JOIN account_move invoice ON invoice.id = credit.reversed_entry_id
          JOIN account_move_line entry ON entry.move_id = credit.id
          JOIN sale_order_line_invoice_rel rel ON rel.invoice_line_id = entry.id
          JOIN account_analytic_line hours ON hours.so_line = rel.order_line_id
         WHERE credit.move_type = 'out_refund'
           AND credit.state = 'posted'
           AND invoice.move_type = 'out_invoice'
           AND hours.project_id IS NOT NULL
           AND hours.timesheet_invoice_id IS NULL
           AND hours.create_date <= invoice.create_date
        ON CONFLICT DO NOTHING
        """
    )
    env.invalidate_all()


def uninstall_hook(env):
    """What was delivered is stored with only the approved hours: count all of them again, as Odoo does."""
    companies = env["res.company"].sudo().search([("pan_invoice_approved", "=", True)])
    companies.write({"pan_invoice_approved": False})
    env.flush_all()

# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging

from odoo.tools import SQL

_logger = logging.getLogger(__name__)


def pre_init_hook(env):
    """Give every line its state here: Odoo would do so record by record, which takes long on years of hours."""
    env.cr.execute(
        SQL(
            """
            ALTER TABLE account_analytic_line
            ADD COLUMN IF NOT EXISTS pan_approval_state varchar DEFAULT 'open'
            """
        )
    )
    env.cr.execute(
        SQL(
            "ALTER TABLE account_analytic_line ALTER COLUMN pan_approval_state DROP DEFAULT"
        )
    )
    # Installed after project_timesheet_holidays: its entries follow the leave they are made of.
    env.cr.execute(
        SQL(
            """
            SELECT column_name FROM information_schema.columns
             WHERE table_name = 'account_analytic_line' AND column_name IN ('holiday_id', 'global_leave_id')
               AND table_schema = current_schema
            """
        )
    )
    for (column,) in env.cr.fetchall():
        env.cr.execute(
            SQL(
                "UPDATE account_analytic_line SET pan_approval_state = 'time_off' WHERE %s IS NOT NULL",
                SQL.identifier(column),
            )
        )


def uninstall_hook(env):
    """The timers that run are lost with their table: write their hours first."""
    for timer in env["pan.timesheet.timer"].sudo().search([]):
        try:
            with env.cr.savepoint():
                user = timer.user_id
                mine = timer.with_user(user).with_context(lang=user.lang, tz=user.tz)
                mine.sudo(False)._book(uninstall=True)
        except Exception:  # noqa: BLE001 - one that cannot be written does not stop the others
            _logger.warning(
                "The timer of user %s from %s could not be written",
                timer.user_id.id,
                timer.started_on,
                exc_info=True,
            )

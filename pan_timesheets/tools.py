# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import hashlib
from datetime import timedelta

from odoo import fields
from odoo.tools import date_utils


def week_of(company, day):
    """The first and last day of the week with ``day`` in it. It is of the company and not of the reader: two approvers
    close the same days."""
    day = fields.Date.to_date(day) or fields.Date.context_today(company.env.user)
    first = int(company.sudo().pan_week_start or 1) - 1
    start = day - timedelta(days=(day.weekday() - first) % 7)
    return start, start + timedelta(days=6)


def period_of(company, day, scale):
    """The first and last day of the day, week or month with ``day`` in it. Anything else is a week."""
    day = fields.Date.to_date(day) or fields.Date.context_today(company.env.user)
    if scale == "day":
        return day, day
    if scale == "month":
        return date_utils.start_of(day, "month"), date_utils.end_of(day, "month")
    return week_of(company, day)


def days_between(first, last):
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def fingerprint(lines):
    """What a screen saw of these hours. It is another one as soon as anything that counts is changed."""
    seen = [
        (
            line.id,
            str(line.date),
            line.project_id.id,
            line.task_id.id,
            round(line.unit_amount, 4),
            line.name,
            line.pan_approval_state,
        )
        for line in lines.sorted("id")
    ]
    return hashlib.sha256(repr(seen).encode()).hexdigest()[:16]

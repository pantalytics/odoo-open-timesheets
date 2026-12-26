# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import models

from ..tools import days_between


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    def _pan_expected_hours(self, first, last):
        """The hours of the contract, by day: ``{employee id: {day: hours}}``.

        By the working hours that are valid on that day and the clock of the employee, without time off and closing
        days. ``None`` for who has no working hours set: there is nothing to compare with.
        """
        result = {}
        employees = self.sudo()
        for tz, group in employees.grouped(lambda e: e.resource_id.tz or "UTC").items():
            zone = pytz.timezone(tz)
            start = zone.localize(datetime.combine(first, time.min))
            stop = zone.localize(datetime.combine(last + timedelta(days=1), time.min))
            by_resource = {employee.resource_id: employee for employee in group}
            fixed = group.resource_id.filtered(lambda r: not r._is_flexible())
            work = (
                fixed._get_valid_work_intervals(start, stop)[0]
                if fixed
                else defaultdict(list)
            )
            for resource in fixed:
                hours = defaultdict(float)
                for begin, end, __ in work[resource.id]:
                    hours[begin.date()] += (end - begin).total_seconds() / 3600
                result[by_resource[resource].id] = dict(hours)
            for resource in group.resource_id - fixed:
                result[by_resource[resource].id] = (
                    None
                    if resource._is_fully_flexible()
                    else resource._pan_flexible_hours(start, stop)
                )
        return result


class ResourceResource(models.Model):
    _inherit = "resource.resource"

    def _pan_flexible_hours(self, start, stop):
        """Hours of a flexible calendar: so many a day, until the week is full."""
        self.ensure_one()
        stop -= timedelta(microseconds=1)
        intervals, per_day, per_week = self._get_flexible_resource_valid_work_intervals(
            start, stop
        )
        hours = defaultdict(float)
        self._get_flexible_resource_work_hours(
            intervals[self.id], per_day[self.id], per_week[self.id], hours
        )
        # Odoo counts from the first day of a week in its own calendar: a week from Monday to Sunday can be in two of
        # those, and would get more than it has.
        most = max(per_week[self.id].values(), default=0)
        result, left = {}, most
        for number, day in enumerate(days_between(start.date(), stop.date())):
            left = left if number % 7 else most
            result[day] = min(left, hours.get(day, 0))
            left -= result[day]
        return result

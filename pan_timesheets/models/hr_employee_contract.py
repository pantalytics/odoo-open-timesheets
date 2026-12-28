# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import models
from odoo.tools.intervals import Intervals

from ..tools import days_between


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    def _pan_expected_hours(self, first, last, fill=True):
        """The hours of the contract, by day: ``{employee id: {day: hours}}``.

        By the working hours that are valid on that day and the clock of the employee, without time off and closing
        days. ``None`` for who has no working hours set: there is nothing to compare with. Without ``fill`` flexible
        hours are not spread over the week: a day has none only when it is off.
        """
        employees = self.sudo()
        every = employees.with_context(active_test=False).version_ids
        by_employee = every.grouped("employee_id")
        parts = {
            employee: by_employee.get(employee, every.browse())
            .with_prefetch(every.ids)
            ._pan_get_parts(first, last)
            for employee in employees
        }
        result = {
            employee.id: None
            if parts[employee] and not any(part[2] for part in parts[employee])
            else {}
            for employee in employees
        }
        # Those with the same working hours and clock together: one question to the database for all of them.
        groups = defaultdict(list)
        for employee, periods in parts.items():
            for start, stop, calendar in periods:
                if calendar:
                    zone = employee.resource_id.tz or "UTC"
                    groups[calendar, zone].append((employee, start, stop))
        for (calendar, zone), periods in groups.items():
            work = calendar._pan_get_hours(
                self.env["resource.resource"]
                .sudo()
                .union(*(employee.resource_id for employee, __, __ in periods)),
                first,
                last,
                pytz.timezone(zone),
            )
            for employee, start, stop in periods:
                hours = work[employee.resource_id.id]
                if calendar.flexible_hours and fill:
                    hours = calendar._pan_fill_weeks(hours, first, start, stop)
                for day in days_between(start, stop):
                    result[employee.id][day] = hours.get(day, 0)
        return result


class HrVersion(models.Model):
    _inherit = "hr.version"

    def _pan_get_parts(self, first, last):
        """The periods with their working hours in these days: ``[(first day, last day, calendar)]``, of the versions of
        one employee.

        Each is valid from its date to the next one, within the contract when it has one.
        """
        versions = (self.filtered("active") or self).sorted("date_version")
        versions = versions.with_prefetch(self._prefetch_ids)  # sorting drops it
        parts = []
        for index, version in enumerate(versions):
            start, stop = max(first, version.date_version), last
            if index + 1 < len(versions):
                following = versions[index + 1].date_version
                stop = min(stop, following - timedelta(days=1))
            if version.contract_date_start:
                start = max(start, version.contract_date_start)
            if version.contract_date_end:
                stop = min(stop, version.contract_date_end)
            if start <= stop:
                parts.append((start, stop, version.resource_calendar_id))
        return parts


class ResourceCalendar(models.Model):
    _inherit = "resource.calendar"

    def _pan_get_hours(self, resources, first, last, zone):
        """The hours a day of these resources with this calendar: ``{resource id: {day: hours}}``."""
        self.ensure_one()
        start = zone.localize(datetime.combine(first, time.min))
        stop = zone.localize(datetime.combine(last + timedelta(days=1), time.min))
        leaves = self._pan_get_leaves(resources, start, stop)
        result = {resource.id: defaultdict(float) for resource in resources}
        if self.flexible_hours:
            for resource in resources:
                hours = result[resource.id]
                for day in days_between(first, last):
                    hours[day] = self.hours_per_day
                for begin, end, leave in leaves[resource.id]:
                    last_moment = max(begin, end - timedelta(microseconds=1))
                    days = days_between(begin.date(), last_moment.date())
                    for day in days:
                        midnight, following = (
                            zone.localize(datetime.combine(d, time.min))
                            for d in (day, day + timedelta(days=1))
                        )
                        part = min(end, following) - max(begin, midnight)
                        off = leave._pan_get_hours_off(
                            self.hours_per_day, part.total_seconds() / 3600, len(days)
                        )
                        hours[day] = max(0, hours[day] - off)
            return result
        # Without the resources: Odoo looks at the working hours these have today.
        work = self._work_intervals_batch(start, stop, tz=zone, compute_leaves=False)[
            False
        ]
        for resource in resources:
            for begin, end, __ in work - Intervals(leaves[resource.id]):
                result[resource.id][begin.date()] += (
                    end - begin
                ).total_seconds() / 3600
        return result

    def _pan_get_leaves(self, resources, start, stop):
        """Time off and closing days: ``{resource id: [(start, stop, leave)]}``, as Odoo chooses them."""
        leaves = self.env["resource.calendar.leaves"].search(
            [
                ("time_type", "=", "leave"),
                # Working hours are for closing days only: somebody's time off lasts when these change.
                "|",
                ("resource_id", "in", resources.ids),
                "&",
                ("resource_id", "=", False),
                ("calendar_id", "in", [False, self.id]),
                ("date_from", "<", stop.astimezone(pytz.utc).replace(tzinfo=None)),
                ("date_to", ">", start.astimezone(pytz.utc).replace(tzinfo=None)),
            ]
        )
        result = defaultdict(list)
        for leave in leaves:
            begin = pytz.utc.localize(leave.date_from).astimezone(start.tzinfo)
            end = pytz.utc.localize(leave.date_to).astimezone(start.tzinfo)
            for resource in leave.resource_id or resources.filtered(
                lambda r, company=leave.company_id: (
                    not company or not r.company_id or r.company_id == company
                )
            ):
                result[resource.id].append((max(start, begin), min(stop, end), leave))
        return result

    def _pan_fill_weeks(self, hours, first, start, stop):
        """So many hours a day, until the week is full. The weeks count from the first day that was asked for, and
        time off makes them shorter. Who starts on Wednesday has what is left of that week then, not all of it on fewer
        days."""
        most = self.hours_per_week or self.full_time_required_hours
        result, left = {}, 0
        for number, day in enumerate(days_between(first, stop)):
            if number % 7 == 0:
                week = days_between(day, day + timedelta(days=6))
                off = sum(self.hours_per_day - hours[d] for d in week if d in hours)
                left = max(0, most - off)
            asked = min(left, hours.get(day, 0))
            left -= asked
            if day >= start:
                result[day] = asked
        return result


class ResourceCalendarLeaves(models.Model):
    _inherit = "resource.calendar.leaves"

    def _pan_get_hours_off(self, per_day, hours, days):
        """What time off takes from a day with flexible hours: what the request says, or without one, as a closing day,
        as long as it lasts that day."""
        self.ensure_one()
        request = self.holiday_id if "holiday_id" in self else None
        if not request:
            return min(per_day, hours)
        if days == 1 and (request.request_unit_half or request.request_unit_hours):
            return request.number_of_hours
        return per_day

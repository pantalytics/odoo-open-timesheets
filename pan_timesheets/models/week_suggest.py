# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime, time, timedelta

import pytz

from odoo import api, models
from odoo.fields import Domain

from ..tools import week_of

MOST_TASKS = 5
MOST_RECENT = 3
RECENT_WEEKS = 4
# Where other modules keep when a task is planned, (start, stop): OCA project_timeline and pan_project_timeline.
PLANNED = [
    ("planned_date_start", "planned_date_end"),
    ("pan_planned_start", "date_deadline"),
]


class TimesheetWeek(models.AbstractModel):
    """Lines to type in that somebody did not use last week, and what is left of the time of a task."""

    _inherit = "pan.timesheet.week"

    @api.model
    def _get_suggestions(self, employee, first, last, known):
        """My open tasks with a deadline or planned work in these days, and where I worked before last week. Not those
        in ``known``: ``{(project id, task id)}``."""
        found = {}
        for task, reason, day in self._get_my_tasks(employee, first, last, known):
            found.setdefault(
                (task.project_id, task), {"reason": reason, "date": day and str(day)}
            )
        found = dict(list(found.items())[:MOST_TASKS])
        known = known | {(project.id, task.id) for project, task in found}
        for project, task in self._get_recent(employee, first, known):
            found[project, task] = {"reason": "recent", "date": False}
        rows = [
            {**self._new_row(project, task), "suggested": suggested}
            for (project, task), suggested in found.items()
        ]
        return [row for row in rows if not row["locked"]]

    @api.model
    def _get_my_tasks(self, employee, first, last, known):
        """``[(task, reason, day)]``, as this user may read them. The days are those of the user."""
        Task = self.env["project.task"]
        zone = pytz.timezone(self.env.user.tz or "UTC")
        start, stop = (
            zone.localize(datetime.combine(day, time.min))
            .astimezone(pytz.utc)
            .replace(tzinfo=None)
            for day in (first, last + timedelta(days=1))
        )
        usable = (
            Domain("is_closed", "=", False)
            & Domain("id", "not in", [task_id for __, task_id in known if task_id])
            & Domain("has_template_ancestor", "=", False)
            & Domain("project_id.active", "=", True)
            & Domain("project_id.allow_timesheets", "=", True)
            & Domain("project_id.is_template", "=", False)
            & Domain("project_id.company_id", "in", [False, employee.company_id.id])
        )
        mine = usable & Domain("user_ids", "in", self.env.uid)
        due = Task.search(
            mine
            & Domain("date_deadline", ">=", start)
            & Domain("date_deadline", "<", stop),
            order="date_deadline, id",
            limit=MOST_TASKS,
        )
        found = [
            (
                task,
                "deadline",
                pytz.utc.localize(task.date_deadline).astimezone(zone).date(),
            )
            for task in due
        ]
        for begin, end in PLANNED:
            if begin in Task._fields and end in Task._fields:
                planned = Task.search(
                    mine & Domain(begin, "<", stop) & Domain(end, ">=", start),
                    order=f"{begin}, id",
                    limit=MOST_TASKS,
                )
                found += [(task, "planned", False) for task in planned]
        # Of Open Planning: what was sent to this user, who may be planned on a task of somebody else.
        Schedule = self.env.get("pan.planning.schedule")
        if Schedule is not None and "task_id" in Schedule._fields:
            shifts = Schedule.search(
                Domain("user_id", "=", self.env.uid)
                & Domain("task_id", "!=", False)
                & Domain("start", "<", stop)
                & Domain("stop", ">", start),
                order="start, id",
            )
            planned = Task.search(
                usable & Domain("id", "in", shifts.sudo().task_id.ids)
            )
            found += [(task, "planned", False) for task in planned]
        return found

    @api.model
    def _get_recent(self, employee, first, known):
        """Where this employee worked in the weeks before last week, the latest first: ``[(project, task)]``."""
        start = week_of(employee.company_id, first)[0] - timedelta(days=7)
        lines = self._search_lines(
            employee, start - timedelta(weeks=RECENT_WEEKS), start - timedelta(days=1)
        ).filtered(lambda line: line.pan_approval_state != "time_off")
        usable = self._get_usable(lines) - known
        places = dict.fromkeys(
            (line.project_id, line.task_id)
            for line in reversed(lines)
            if (line.project_id.id, line.task_id.id) in usable
        )
        return list(places)[:MOST_RECENT]

    @api.model
    def _add_allocated(self, rows, unit):
        """The allocated and spent time of the tasks that this user may read, as the task itself shows it."""
        ids = [row["task"]["id"] for row in rows if row["task"]]
        tasks = self.env["project.task"].browse(ids)._filtered_access("read")
        allocated = {
            task.id: {
                "value": task.allocated_hours * unit["factor"],
                "spent": task.total_hours_spent * unit["factor"],
            }
            for task in tasks
            if task.allocated_hours > 0
        }
        for row in rows:
            task = row["task"] or {}
            row["allocated"] = allocated.get(task.get("id"), False)
        return rows

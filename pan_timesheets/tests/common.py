# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import date

from freezegun import freeze_time

from odoo.tests import TransactionCase, new_test_user

# A Friday, 10:00 in Amsterdam. The week of the tests is this one: Monday 7 to Sunday 13 January 2030.
NOW = "2030-01-11 09:00:00"
TZ = "Europe/Amsterdam"
MON, TUE, WED, THU, FRI, SAT, SUN = (date(2030, 1, day) for day in range(7, 14))

USER = "hr_timesheet.group_hr_timesheet_user"
APPROVER = "hr_timesheet.group_hr_timesheet_approver"
ADMINISTRATOR = "hr_timesheet.group_timesheet_manager"


class TimesheetCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        clock = freeze_time(NOW)
        clock.start()
        cls.addClassCleanup(clock.stop)
        cls.env = cls.env(
            context={**cls.env.context, "tracking_disable": True, "tz": TZ}
        )
        cls.env.ref("base.lang_en").week_start = "1"
        cls.company = cls.env["res.company"].create(
            {"name": "Time Company", "email": "time@example.com"}
        )
        cls.calendar = cls.env["resource.calendar"].create(
            {"name": "40 hours", "company_id": cls.company.id, "tz": TZ}
        )
        cls.company.resource_calendar_id = cls.calendar
        cls.env.user.write({"company_ids": [(4, cls.company.id)]})
        cls.env = cls.env(
            context={**cls.env.context, "allowed_company_ids": cls.company.ids}
        )
        cls.company = cls.company.with_env(cls.env)
        cls.boss = cls.make_person("Boss", APPROVER)
        cls.ann = cls.make_person("Ann", parent_id=cls.boss.id)
        cls.bob = cls.make_person("Bob", parent_id=cls.boss.id)
        cls.eve = cls.make_person("Eve", APPROVER)
        cls.admin = cls.make_person("Admin", ADMINISTRATOR)
        cls.project = cls.make_project("Website")
        cls.design, cls.build = cls.env["project.task"].create(
            [
                {"name": name, "project_id": cls.project.id}
                for name in ("Design", "Build")
            ]
        )
        cls.Line = cls.env["account.analytic.line"]

    @classmethod
    def make_user(cls, name, groups, company=None):
        company = company or cls.company
        return new_test_user(
            cls.env,
            f"time_{name.lower()}",
            groups=groups,
            name=name,
            company_id=company.id,
            company_ids=[(6, 0, company.ids)],
            tz=TZ,
            email=f"{name.lower()}@example.com",
        )

    @classmethod
    def make_person(cls, name, groups=USER, **values):
        """An employee with a user."""
        company = cls.env["res.company"].browse(
            values.get("company_id", cls.company.id)
        )
        user = cls.make_user(name, groups, company)
        employee = cls.env["hr.employee"].create(
            {
                "name": name,
                "user_id": user.id,
                "work_email": f"{name.lower()}@example.com",
                "company_id": company.id,
                "resource_calendar_id": cls.calendar.id,
                "tz": TZ,
                "date_version": "2020-01-01",
                "contract_date_start": "2020-01-01",
                **values,
            }
        )
        employee.resource_id.tz = values.get("tz", TZ)
        return employee

    @classmethod
    def make_project(cls, name, **values):
        return cls.env["project.project"].create(
            {
                "name": name,
                "allow_timesheets": True,
                "privacy_visibility": "employees",
                "company_id": cls.company.id,
                **values,
            }
        )

    @classmethod
    def write_hours(cls, employee, day, hours, task=None, **values):
        """Hours the employee wrote."""
        task = cls.design if task is None else task
        return (
            cls.env["account.analytic.line"]
            .with_user(employee.user_id)
            .create(
                {
                    "employee_id": employee.id,
                    "project_id": task.project_id.id or cls.project.id,
                    "task_id": task.id,
                    "date": day,
                    "unit_amount": hours,
                    **values,
                }
            )
            .with_env(cls.env)
        )

    def calendar_of(self, days, **values):
        """Working hours: (day of the week, from, to)."""
        return self.env["resource.calendar"].create(
            {
                "name": "Some days",
                "company_id": self.company.id,
                "tz": TZ,
                "attendance_ids": [(5, 0, 0)]
                + [
                    (
                        0,
                        0,
                        {
                            "name": "Day",
                            "dayofweek": str(day),
                            "hour_from": start,
                            "hour_to": stop,
                        },
                    )
                    for day, start, stop in days
                ],
                **values,
            }
        )

    def week(self, employee):
        return self.env["pan.timesheet.week"].with_user(employee.user_id)

    def team_row(self, approver, employee, day=MON):
        people = self.week(approver).get_team(str(day))["people"]
        return next((row for row in people if row["id"] == employee.id), None)

    def approve(self, approver, *employees, day=MON):
        rows = [self.team_row(approver, employee, day) for employee in employees]
        return self.week(approver).approve_week(
            str(day), [{"id": row["id"], "seen": row["seen"]} for row in rows]
        )

    def save(self, user, employee, day, value, task=None, seen=None, **line):
        """Type a value in a cell, as the screen does."""
        task = self.design if task is None else task
        week = self.week(user).get_week(employee.id, str(day))
        cell = next(
            (
                row["cells"].get(str(day))
                for row in week["rows"]
                if (row["task"] or {}).get("id") == task.id
            ),
            None,
        )
        entries = (
            [
                {"id": entry["id"], "value": value, "name": entry["name"]}
                for entry in cell["lines"][:1]
            ]
            if cell
            else [{"value": value, "name": ""}]
        )
        entries[0].update(line)
        return self.week(user).save_cell(
            employee.id,
            task.project_id.id,
            task.id,
            str(day),
            seen or (cell or {}).get("seen") or week["empty"],
            entries,
        )

    def hours(self, employee, day):
        return self.Line.search(
            [("employee_id", "=", employee.id), ("date", "=", day)], order="id"
        ).mapped("unit_amount")

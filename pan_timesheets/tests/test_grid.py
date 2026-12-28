# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging
from datetime import date, datetime, timedelta

import freezegun.api

from odoo.exceptions import AccessError, UserError

from .common import APPROVER, FRI, MON, SAT, SUN, TUE, WED, TimesheetCase

_logger = logging.getLogger(__name__)


class TestScale(TimesheetCase):
    def grid(self, user, employee=None, day=MON, scale="month"):
        return self.week(user).get_week((employee or user).id, str(day), scale)

    def test_periods(self):
        """G01, G02: the day or month, with where Previous and Next go."""
        for day, scale, *expected in (
            (WED, "day", WED, WED, TUE, date(2030, 1, 10), 1),
            (MON, "week", MON, SUN, date(2029, 12, 31), date(2030, 1, 14), 7),
            (MON, "month", *map(date.fromisoformat, MONTH), 31),
            (date(2028, 2, 29), "month", *map(date.fromisoformat, LEAP), 29),
            (MON, "year", MON, SUN, date(2029, 12, 31), date(2030, 1, 14), 7),
        ):
            with self.subTest(day=day, scale=scale):
                grid = self.grid(self.ann, day=day, scale=scale)
                self.assertEqual(
                    [grid[name] for name in ("first", "last", "previous", "next")],
                    [str(value) for value in expected[:4]],
                )
                self.assertEqual(len(grid["days"]), expected[4])
        self.assertEqual(self.grid(self.ann, scale="year")["scale"], "week")

    def test_save_answers_with_the_same_period(self):
        """G02: the same rules for a cell, whatever is around it."""
        for scale in ("day", "month"):
            with self.subTest(scale=scale):
                empty = self.grid(self.ann, day=TUE, scale=scale)["empty"]
                args = (self.ann.id, self.project.id, self.design.id, str(TUE))
                call = self.week(self.ann).save_cell
                result = call(*args, empty, [{"value": 3}], scale)
                self.assertFalse(result["changed"])
                self.assertEqual(result["week"]["scale"], scale)
                self.assertEqual(self.hours(self.ann, TUE), [3])
                # An old screen writes nothing.
                again = call(*args, empty, [{"value": 5}], scale)
                self.assertTrue(again["changed"])
                self.assertEqual(self.hours(self.ann, TUE), [3])
                self.Line.search([("employee_id", "=", self.ann.id)]).unlink()

    def test_lock_in_a_month(self):
        """G03: the approved week is closed in the month, the rest is not."""
        self.write_hours(self.ann, MON, 8)
        self.approve(self.boss, self.ann)
        month = self.grid(self.ann)
        closed = [day["date"] for day in month["days"] if day["closed"]]
        self.assertEqual(closed, [f"2030-01-{day:02}" for day in range(7, 12)])
        self.assertEqual(month["state"], "partly")
        self.assertEqual(self.grid(self.ann, scale="day")["state"], "approved")
        [ann, _bob] = self.week(self.boss).get_team_grid(str(MON), "month")["people"]
        self.assertEqual(ann["state"], "partly")
        # The first week too, that nothing was written in: every working day up to today is approved now.
        self.env["pan.timesheet.approval"]._close(self.ann, date(2030, 1, 1), MON)
        self.assertEqual(self.grid(self.ann)["state"], "approved")
        with self.assertRaises(UserError), self.env.cr.savepoint():
            self.week(self.ann).save_cell(
                self.ann.id,
                self.project.id,
                self.design.id,
                str(TUE),
                month["empty"],
                [{"value": 1}],
                "month",
            )

    def test_contract(self):
        """G03: the contract of a month, and of a day of flexible hours what its week gives it."""
        self.assertEqual(sum(d["expected"] for d in self.grid(self.ann)["days"]), 184)
        self.bob.resource_calendar_id = self.env["resource.calendar"].create(
            {
                "name": "Flexible",
                "company_id": self.company.id,
                "flexible_hours": True,
                "hours_per_day": 8,
                "full_time_required_hours": 24,
                "hours_per_week": 24,
            }
        )
        week = self.grid(self.bob, scale="week")
        self.assertEqual([d["expected"] for d in week["days"]], [8, 8, 8, 0, 0, 0, 0])
        for day, hours in ((MON, 8), (FRI, 0)):
            [only] = self.grid(self.bob, day=day, scale="day")["days"]
            self.assertEqual(only["expected"], hours)
        month = {d["date"]: d["expected"] for d in self.grid(self.bob)["days"]}
        for day in week["days"]:
            self.assertEqual(month[day["date"]], day["expected"])

    def test_not_of_somebody_else(self):
        for scale in ("day", "month"):
            with self.assertRaises(AccessError):
                self.grid(self.bob, self.ann, scale=scale)


MONTH = ("2030-01-01", "2030-01-31", "2029-12-01", "2030-02-01")
LEAP = ("2028-02-01", "2028-02-29", "2028-01-01", "2028-03-01")


class TestSuggestions(TimesheetCase):
    def suggested(self, user=None, scale="week", day=MON):
        rows = self.week(user or self.ann).get_week(False, str(day), scale)["rows"]
        return [
            (row["task"] or row["project"])["name"] + " " + row["suggested"]["reason"]
            for row in rows
            if row["suggested"]
        ]

    def make_task(self, name, day=None, **values):
        return self.env["project.task"].create(
            {
                "name": name,
                "project_id": self.project.id,
                "user_ids": [(6, 0, self.ann.user_id.ids)],
                "date_deadline": day and datetime.combine(day, datetime.min.time()),
                **values,
            }
        )

    def test_my_deadlines(self):
        """G04: my open tasks with a deadline in these days, and nobody else's."""
        self.make_task("Mine", WED)
        self.make_task("Next Month", date(2030, 2, 5))
        self.make_task("No Deadline")
        self.make_task("Done", WED, state="1_done")
        self.make_task("Archived", WED, active=False)
        self.make_task("Of Bob", WED, user_ids=[(6, 0, self.bob.user_id.ids)])
        no_hours = self.make_project("No Hours", allow_timesheets=False)
        self.make_task("Without Hours", WED, project_id=no_hours.id)
        template = self.make_project("Template", is_template=True)
        self.make_task("Of a Template", WED, project_id=template.id)
        self.assertEqual(self.suggested(), ["Mine deadline"])
        self.assertEqual(self.suggested(self.bob), ["Of Bob deadline"])
        self.assertEqual(self.suggested(scale="day"), [])
        self.assertEqual(self.suggested(scale="day", day=WED), ["Mine deadline"])
        self.assertEqual(
            self.suggested(scale="month", day=date(2030, 2, 1)),
            ["Next Month deadline"],
        )
        week = self.week(self.boss).get_week(self.ann.id, str(MON))
        self.assertEqual(week["rows"], [])

    def test_deadline_on_the_clock_of_the_user(self):
        """G04: 23:30 UTC on Sunday is Monday in Amsterdam."""
        self.make_task("Late", date_deadline=datetime(2030, 1, 13, 23, 30))
        self.assertEqual(self.suggested(), [])
        rows = self.week(self.ann).get_week(False, "2030-01-14")["rows"]
        self.assertEqual(rows[0]["suggested"]["date"], "2030-01-14")

    def test_planned(self):
        """G04: planned work, of the task or of a shift that was sent to me."""
        Schedule = self.env.get("pan.planning.schedule")
        if Schedule is None or "task_id" not in Schedule._fields:
            _logger.info("Not run without pan_planning_project")
            return
        task = self.make_task("Of a Shift", user_ids=False)
        shift = self.env["pan.planning.shift"].create(
            {
                "resource_id": self.ann.resource_id.id,
                "company_id": self.company.id,
                "start": datetime(2030, 1, 9, 8),
                "stop": datetime(2030, 1, 9, 12),
                "project_id": self.project.id,
                "task_id": task.id,
            }
        )
        self.env.flush_all()
        self.assertEqual(self.suggested(), [], "Not sent yet")
        shift._publish()
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertEqual(self.suggested(), ["Of a Shift planned"])
        self.assertEqual(self.suggested(self.bob), [])
        self.assertEqual(self.suggested(scale="day"), [])
        if "pan_planned_start" in self.env["project.task"]._fields:
            self.make_task(
                "Long", date(2030, 2, 5), pan_planned_start=datetime(2030, 1, 2)
            )
            self.assertIn("Long planned", self.suggested())

    def test_private_project(self):
        """G04: what the employee may not read is not named."""
        private = self.make_project("Secret", privacy_visibility="followers")
        self.make_task("Hidden", WED, project_id=private.id)
        self.assertEqual(self.suggested(), [])
        private.message_subscribe(self.ann.user_id.partner_id.ids)
        self.assertEqual(self.suggested(), ["Hidden deadline"])

    def test_another_company(self):
        other = self.env["res.company"].create({"name": "Other Company"})
        self.ann.user_id.company_ids |= other
        project = self.make_project("There", company_id=other.id)
        self.make_task("There", WED, project_id=project.id)
        week = (
            self.week(self.ann)
            .with_context(allowed_company_ids=[self.company.id, other.id])
            .get_week()
        )
        self.assertEqual(week["rows"], [])

    def test_recent(self):
        """G05: where I worked in the weeks before last week, the latest first and three at most."""
        old = [self.make_task(f"Old {n}", user_ids=False) for n in range(5)]
        for number, task in enumerate(old):
            self.write_hours(self.ann, MON - timedelta(days=10 + number), 1, task)
        self.write_hours(self.ann, MON - timedelta(days=60), 1, self.build)
        self.write_hours(self.ann, MON - timedelta(days=12), 1, self.design)
        self.write_hours(self.ann, MON - timedelta(days=3), 1, self.design)
        old[1].state = "1_done"
        week = self.week(self.ann).get_week()
        self.assertEqual(
            [
                (row["task"]["name"], (row["suggested"] or {}).get("reason"))
                for row in week["rows"]
            ],
            [
                ("Design", None),
                ("Old 0", "recent"),
                ("Old 2", "recent"),
                ("Old 3", "recent"),
            ],
        )

    def test_limited_and_silent(self):
        """G06: a few, and none of them leaves anything behind. With hours it is a line as any other."""
        tasks = [self.make_task(f"Task {n}", WED) for n in range(9)]
        self.assertEqual(len(self.suggested()), 5)
        self.assertEqual(self.hours(self.ann, WED), [])
        self.save(self.ann, self.ann, WED, 2, tasks[0])
        rows = self.week(self.ann).get_week()["rows"]
        self.assertEqual(rows[0]["task"]["name"], "Task 0")
        self.assertFalse(rows[0]["suggested"])
        self.assertEqual(len([row for row in rows if row["suggested"]]), 5)

    def test_none_when_approved(self):
        self.make_task("Mine", WED)
        self.write_hours(self.ann, MON, 8)
        self.approve(self.boss, self.ann)
        self.assertEqual(self.suggested(scale="day"), [])


class TestAllocated(TimesheetCase):
    def allocated(self, user, employee=None):
        week = self.week(user).get_week((employee or user).id, str(MON))
        return [row["allocated"] for row in week["rows"]]

    def test_time_left(self):
        """G07: allocated and spent, by everybody and on sub-tasks, as the task says."""
        self.design.allocated_hours = 8
        self.write_hours(self.ann, MON, 3)
        self.write_hours(self.bob, MON, 2)
        self.assertEqual(self.allocated(self.ann), [{"value": 8, "spent": 5}])
        result = self.save(self.ann, self.ann, MON, 9)
        self.assertEqual(
            result["week"]["rows"][0]["allocated"], {"value": 8, "spent": 11}
        )
        self.design.allocated_hours = 0
        self.assertEqual(self.allocated(self.ann), [False])

    def test_in_days(self):
        self.company.timesheet_encode_uom_id = self.env.ref("uom.product_uom_day")
        self.design.allocated_hours = 16
        self.write_hours(self.ann, MON, 4)
        self.assertEqual(self.allocated(self.ann), [{"value": 2, "spent": 0.5}])

    def test_not_of_a_task_out_of_reach(self):
        """G07: the hours are the employee's, the budget of a project they do not see is not."""
        self.design.allocated_hours = 8
        self.write_hours(self.ann, MON, 3)
        self.project.privacy_visibility = "followers"
        self.project.message_unsubscribe(self.ann.user_id.partner_id.ids)
        self.assertEqual(self.allocated(self.ann), [False])


class TestTeamGrid(TimesheetCase):
    def grid(self, person, day=MON, scale="week"):
        return self.week(person).get_team_grid(str(day), scale)

    def test_team(self):
        """G10: my people, by day, with what is behind it."""
        self.write_hours(self.ann, MON, 3)
        self.write_hours(self.ann, MON, 2, self.build)
        self.write_hours(self.ann, MON, 1, self.build)
        self.write_hours(self.ann, SAT, 4, self.build)
        grid = self.grid(self.boss)
        ann, bob = grid["people"]
        self.assertEqual((ann["name"], bob["name"]), ("Ann", "Bob"))
        self.assertEqual(
            [(row["task"]["name"], row["cells"]) for row in ann["rows"]],
            [("Build", {str(MON): 3, str(SAT): 4}), ("Design", {str(MON): 3})],
        )
        self.assertEqual(bob["rows"], [])
        self.assertEqual(ann["expected"][str(MON)], 8)
        self.assertEqual(ann["state"], "open")
        self.assertEqual(len(grid["days"]), 7)
        self.assertEqual(len(self.grid(self.boss, scale="month")["days"]), 31)

    def test_who(self):
        """G11: nobody else's, and not for who approves nobody."""
        self.assertEqual(self.grid(self.eve)["people"], [])
        with self.assertRaises(AccessError):
            self.grid(self.ann)
        names = {person["name"] for person in self.grid(self.admin)["people"]}
        self.assertLessEqual({"Ann", "Bob", "Boss", "Admin"}, names)
        other = self.env["res.company"].create({"name": "Other Company"})
        self.env.user.company_ids |= other
        self.make_person("Olga", company_id=other.id)
        names = {person["name"] for person in self.grid(self.admin)["people"]}
        self.assertNotIn("Olga", names)

    def test_state_as_in_approve(self):
        """G10: Approved and Partly are what Approve says."""
        self.write_hours(self.ann, MON, 3)
        self.write_hours(self.bob, MON, 3)
        self.write_hours(self.bob, TUE, 0)
        self.approve(self.boss, self.ann)
        for _again in range(2):
            states = {p["name"]: p["state"] for p in self.grid(self.boss)["people"]}
            for person in (self.ann, self.bob):
                row = self.team_row(self.boss, person)
                self.assertEqual(states[person.name], row["state"])
            line = self.Line.search([("employee_id", "=", self.bob.id)], limit=1)
            line.with_user(self.boss.user_id)._pan_approve()
        self.assertEqual(states["Ann"], "approved")
        [ann] = [p for p in self.grid(self.boss)["people"] if p["name"] == "Ann"]
        self.assertEqual(ann["closed"], [f"2030-01-{day:02}" for day in range(7, 12)])

    def test_who_left(self):
        """G11: somebody who left is there in the weeks with hours."""
        self.write_hours(self.ann, MON, 3)
        self.ann.active = False
        names = [person["name"] for person in self.grid(self.boss)["people"]]
        self.assertEqual(names, ["Ann", "Bob"])
        after = self.grid(self.boss, day=date(2030, 2, 11))
        self.assertEqual([person["name"] for person in after["people"]], ["Bob"])

    def test_days_of_a_company(self):
        self.company.timesheet_encode_uom_id = self.env.ref("uom.product_uom_day")
        [ann, _bob] = self.grid(self.boss)["people"]
        self.assertEqual(ann["unit"], {"name": "days", "factor": 0.125})

    def test_speed(self):
        """G12: a month of 30 people and 3000 entries."""
        people = self.env["hr.employee"].create(
            [
                {
                    "name": f"Person {number}",
                    "company_id": self.company.id,
                    "parent_id": self.boss.id,
                    "resource_calendar_id": self.calendar.id,
                    "date_version": "2020-01-01",
                    "contract_date_start": "2020-01-01",
                }
                for number in range(28)
            ]
        )
        projects = [self.make_project(f"Project {number}") for number in range(20)]
        tasks = self.env["project.task"].create(
            [
                {"name": f"Task {number}", "project_id": projects[number % 20].id}
                for number in range(100)
            ]
        )
        everybody = people | self.ann | self.bob
        self.Line.create(
            [
                {
                    "employee_id": everybody[number % 30].id,
                    "project_id": tasks[number % 97].project_id.id,
                    "task_id": tasks[number % 97].id,
                    "date": date(2030, 1, 1 + number // 30 % 31),
                    "unit_amount": 1 + number % 3,
                }
                for number in range(3000)
            ]
        )
        self.env.flush_all()
        self.env.invalidate_all()
        # The clock of the tests stands still, this one does not.
        start = freezegun.api.real_perf_counter()
        month = self.grid(self.boss, scale="month")
        took = freezegun.api.real_perf_counter() - start
        self.assertEqual(len(month["people"]), 30)
        total = sum(
            hours
            for person in month["people"]
            for row in person["rows"]
            for hours in row["cells"].values()
        )
        self.assertEqual(total, 6000)
        self.assertLess(took, 2)
        _logger.info("A team month of 3000 entries took %.2f s", took)

    def test_approver_without_people(self):
        nobody = self.make_person("Nobody", APPROVER)
        self.assertEqual(self.grid(nobody, scale="month")["people"], [])

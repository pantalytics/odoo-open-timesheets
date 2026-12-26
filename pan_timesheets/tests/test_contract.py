# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import date

from freezegun import freeze_time

from .common import FRI, MON, SUN, THU, TUE, WED, TimesheetCase


class TestContract(TimesheetCase):
    def expected(self, employee, first=MON, last=SUN):
        hours = employee._pan_expected_hours(first, last)[employee.id]
        return hours and {day: round(h, 2) for day, h in hours.items() if h}

    def test_full_time(self):
        """C01"""
        self.assertEqual(sum(self.expected(self.ann).values()), 40)
        self.write_hours(self.ann, MON, 6)
        week = self.week(self.ann).get_week()
        self.assertEqual([day["expected"] for day in week["days"]], [8] * 5 + [0, 0])

    def test_part_time(self):
        """C02"""
        self.ann.resource_calendar_id = self.calendar_of([(0, 9, 13), (2, 9, 17)])
        self.assertEqual(self.expected(self.ann), {MON: 4, WED: 8})

    def test_days_off(self):
        """C03: a day off of the employee, and a closing day of everybody."""
        self.env["resource.calendar.leaves"].create(
            [
                {
                    "name": "Off",
                    "calendar_id": self.calendar.id,
                    "resource_id": self.ann.resource_id.id,
                    "company_id": self.company.id,
                    "date_from": "2030-01-06 23:00:00",
                    "date_to": "2030-01-07 22:59:59",
                },
                {
                    "name": "Closed",
                    "calendar_id": False,
                    "resource_id": False,
                    "company_id": self.company.id,
                    "date_from": "2030-01-07 23:00:00",
                    "date_to": "2030-01-08 22:59:59",
                },
            ]
        )
        self.assertEqual(sum(self.expected(self.ann).values()), 24)
        self.assertNotIn(MON, self.expected(self.ann))
        self.assertNotIn(TUE, self.expected(self.ann))
        self.assertIn(MON, self.expected(self.bob))

    def test_time_zones(self):
        """C05: the days of who works on the other side of the world are their own."""
        for tz in ("Pacific/Auckland", "America/Los_Angeles", "Asia/Kolkata"):
            with self.subTest(tz=tz):
                self.ann.resource_calendar_id = self.calendar_of([(0, 0, 8)], tz=tz)
                self.ann.tz = tz
                self.ann.resource_id.tz = tz
                self.assertEqual(self.expected(self.ann), {MON: 8})

    def test_contract_starts(self):
        """C06: only the days of the contract."""
        self.ann.write({"contract_date_start": WED, "contract_date_end": "2030-01-10"})
        self.assertEqual(sorted(self.expected(self.ann)), [WED, date(2030, 1, 10)])

    def test_flexible(self):
        """C07: so many hours a day, or nothing to compare with."""
        flexible = self.env["resource.calendar"].create(
            {
                "name": "Flexible",
                "company_id": self.company.id,
                "tz": "Europe/Amsterdam",
                "schedule_type": "flexible",
                "hours_per_day": 7,
                "hours_per_week": 21,
            }
        )
        self.ann.resource_calendar_id = flexible
        self.assertEqual(sum(self.expected(self.ann).values()), 21)
        self.ann.resource_calendar_id = False
        self.assertIsNone(self.ann._pan_expected_hours(MON, SUN)[self.ann.id])
        week = self.week(self.ann).get_week()
        self.assertEqual({day["expected"] for day in week["days"]}, {None})
        self.assertIsNone(self.team_row(self.boss, self.ann)["expected"])

    def make_flexible(self, per_day=8, per_week=40):
        return self.env["resource.calendar"].create(
            {
                "name": "Flexible",
                "company_id": self.company.id,
                "tz": "Europe/Amsterdam",
                "schedule_type": "flexible",
                "hours_per_day": per_day,
                "hours_per_week": per_week,
            }
        )

    def test_other_working_hours_later(self):
        """C08: a past week keeps the working hours it had, fixed or flexible."""
        half = self.calendar_of([(day, 8, 12) for day in range(5)])
        flexible = self.make_flexible()
        before = self.expected(self.ann)
        for later in (half, flexible):
            with self.subTest(later=later.name), self.env.cr.savepoint() as savepoint:
                self.ann.create_version(
                    {"date_version": "2030-02-01", "resource_calendar_id": later.id}
                )
                self.env.flush_all()
                self.env.invalidate_all()
                with freeze_time("2030-03-01 09:00:00"):
                    self.ann._compute_current_version_id()
                    self.assertEqual(self.expected(self.ann), before)
                savepoint.rollback()
        # The other way: flexible until Tuesday, half days after that.
        self.ann.resource_calendar_id = flexible
        self.ann.create_version({"date_version": WED, "resource_calendar_id": half.id})
        self.env.flush_all()
        self.env.invalidate_all()
        with freeze_time("2030-03-01 09:00:00"):
            self.ann._compute_current_version_id()
            self.assertEqual(
                self.expected(self.ann), {MON: 8, TUE: 8, WED: 4, THU: 4, FRI: 4}
            )

    def test_versions_without_contract(self):
        """C09: without contract dates the versions count, from the first one on."""
        self.ann.write({"contract_date_start": False, "date_version": TUE})
        self.ann.create_version(
            {
                "date_version": THU,
                "resource_calendar_id": self.calendar_of([(3, 8, 10)]).id,
            }
        )
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertEqual(self.expected(self.ann), {TUE: 8, WED: 8, THU: 2})

    def test_flexible_from_wednesday(self):
        """C08: the week that changes in the middle does not ask for a whole flexible week on the days that are left."""
        flexible = self.make_flexible(8, 40)
        self.ann.create_version(
            {"date_version": WED, "resource_calendar_id": flexible.id}
        )
        hours = self.expected(self.ann)
        self.assertEqual(sum(hours.values()), 40)
        self.assertEqual(hours, dict.fromkeys([MON, TUE, WED, THU, FRI], 8))

    def test_flexible_closing_hours(self):
        """C12: a closing day of some hours takes those hours off a flexible day."""
        self.ann.resource_calendar_id = self.make_flexible()
        for start, stop in (("07 12:00", "07 16:00"), ("08 07:00", "08 16:00")):
            self.env["resource.calendar.leaves"].create(
                {
                    "name": "Closed",
                    "company_id": self.company.id,
                    "date_from": f"2030-01-{start}:00",
                    "date_to": f"2030-01-{stop}:00",
                }
            )
        hours = self.ann._pan_expected_hours(MON, SUN, fill=False)[self.ann.id]
        self.assertEqual((hours[MON], hours[TUE], hours[WED]), (4, 0, 8))

    def test_flexible_day_off(self):
        """C10: a day off takes a day, also from the week."""
        self.ann.resource_calendar_id = self.make_flexible(7, 21)
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Off",
                "calendar_id": self.ann.resource_calendar_id.id,
                "resource_id": self.ann.resource_id.id,
                "company_id": self.company.id,
                "date_from": "2030-01-06 23:00:00",
                "date_to": "2030-01-07 22:59:59",
            }
        )
        self.assertEqual(self.expected(self.ann), {TUE: 7, WED: 7})

    def test_summer_time(self):
        """The day the clock moves has the hours of any other day."""
        calendar = self.calendar_of([(6, 9, 17)])
        self.ann.resource_calendar_id = calendar
        sunday = date(2030, 3, 31)
        self.assertEqual(self.expected(self.ann, sunday, sunday), {sunday: 8})

    def test_friday(self):
        self.assertIn(FRI, self.expected(self.ann))

    def test_day_off_and_other_working_hours(self):
        """C11: time off of somebody lasts when the working hours change: these are for closing days only."""
        half = self.calendar_of([(day, 8, 12) for day in range(5)])
        self.ann.create_version({"date_version": WED, "resource_calendar_id": half.id})
        self.env.flush_all()
        self.env["resource.calendar.leaves"].create(
            [
                {
                    "name": name,
                    "calendar_id": self.calendar.id,
                    "resource_id": resource,
                    "company_id": self.company.id,
                    "date_from": f"2030-01-{before} 23:00:00",
                    "date_to": f"2030-01-{day} 22:59:59",
                }
                for name, resource, before, day in (
                    ("Holiday", self.ann.resource_id.id, "07", "10"),
                    ("Closed", False, "10", "11"),
                )
            ]
        )
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertEqual(self.expected(self.ann), {MON: 8, FRI: 4})

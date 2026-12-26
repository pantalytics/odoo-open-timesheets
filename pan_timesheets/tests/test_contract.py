# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import date

from .common import FRI, MON, SUN, TUE, WED, TimesheetCase


class TestContract(TimesheetCase):
    def expected(self, employee, first=MON, last=SUN):
        hours = employee._pan_expected_hours(first, last)[employee.id]
        return hours and {day: round(h, 2) for day, h in hours.items() if h}

    def make_calendar(self, days, tz="Europe/Amsterdam", **values):
        return self.env["resource.calendar"].create(
            {
                "name": "Some days",
                "company_id": self.company.id,
                "tz": tz,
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

    def test_full_time(self):
        """C01"""
        self.assertEqual(sum(self.expected(self.ann).values()), 40)
        self.write_hours(self.ann, MON, 6)
        week = self.week(self.ann).get_week()
        self.assertEqual([day["expected"] for day in week["days"]], [8] * 5 + [0, 0])

    def test_part_time(self):
        """C02"""
        self.ann.resource_calendar_id = self.make_calendar([(0, 9, 13), (2, 9, 17)])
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
                self.ann.resource_calendar_id = self.make_calendar([(0, 0, 8)], tz)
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

    def test_summer_time(self):
        """The day the clock moves has the hours of any other day."""
        calendar = self.make_calendar([(6, 9, 17)])
        self.ann.resource_calendar_id = calendar
        sunday = date(2030, 3, 31)
        self.assertEqual(self.expected(self.ann, sunday, sunday), {sunday: 8})

    def test_friday(self):
        self.assertIn(FRI, self.expected(self.ann))

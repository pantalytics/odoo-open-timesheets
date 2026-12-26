# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import MON, TUE, TimesheetCase

MON_KEY = str(MON)


@tagged("post_install", "-at_install")
class TestHolidays(TimesheetCase):
    """With project_timesheet_holidays, which writes entries of leave. The CI installs it with us."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if "holiday_id" not in cls.env["account.analytic.line"]:
            return
        # Made for a company when it is created, or here for one that has none.
        cls.type = cls.env["hr.leave.type"].create(
            {
                "name": "Day Off",
                "requires_allocation": False,
                "leave_validation_type": "no_validation",
                "company_id": cls.company.id,
            }
        )

    def setUp(self):
        super().setUp()
        if "holiday_id" not in self.Line:
            self.assertNotIn(
                "project_timesheet_holidays", self.env.registry._init_modules
            )

    def leave(self, day):
        leave = (
            self.env["hr.leave"]
            .with_context(leave_fast_create=True)
            .create(
                {
                    "name": "Off",
                    "employee_id": self.ann.id,
                    "holiday_status_id": self.type.id,
                    "request_date_from": day,
                    "request_date_to": day,
                }
            )
        )
        if leave.state != "validate":
            leave.action_approve()
        return leave

    def test_leave_in_approved_week(self):
        """L10, C04: the entries follow the leave, before and after the approval, and count once."""
        if "holiday_id" not in self.Line:
            return
        first = self.leave(MON)
        entry = self.Line.search([("holiday_id", "=", first.id)])
        self.assertEqual(entry.pan_approval_state, "time_off")
        self.assertEqual(entry.unit_amount, 8)
        row = self.team_row(self.boss, self.ann)
        self.assertEqual((row["value"], row["expected"], row["open"]), (8, 40, 0))
        self.assertFalse(row["waiting"])

        self.write_hours(self.ann, "2030-01-09", 8)
        self.approve(self.boss, self.ann)
        with self.assertRaises(UserError):
            entry.with_user(self.ann.user_id).unit_amount = 1
        second = self.leave(TUE)
        self.assertEqual(
            self.Line.search([("holiday_id", "=", second.id)]).pan_approval_state,
            "time_off",
        )
        first.action_refuse()
        self.assertFalse(entry.exists())
        week = self.week(self.ann).get_week()
        self.assertEqual(sum(day["expected"] for day in week["days"]), 40)

    def test_leave_in_the_week(self):
        """W22: the line of time off is shown, but not to type in: Odoo refuses every entry there."""
        if "holiday_id" not in self.Line:
            return
        entry = self.Line.search([("holiday_id", "=", self.leave(MON).id)])
        week = self.week(self.ann).get_week()
        [row] = [r for r in week["rows"] if r["project"]["id"] == entry.project_id.id]
        self.assertTrue(row["locked"])
        self.assertTrue(all(line["locked"] for line in row["cells"][MON_KEY]["lines"]))

    def test_closing_day(self):
        """A public holiday in an approved week."""
        if "holiday_id" not in self.Line:
            return
        self.write_hours(self.ann, "2030-01-09", 8)
        self.approve(self.boss, self.ann)
        closing = self.env["resource.calendar.leaves"].create(
            {
                "name": "Closed",
                "calendar_id": self.calendar.id,
                "company_id": self.company.id,
                "date_from": "2030-01-06 23:00:00",
                "date_to": "2030-01-07 22:59:59",
            }
        )
        entries = self.Line.search(
            [("global_leave_id", "=", closing.id), ("employee_id", "=", self.ann.id)]
        )
        self.assertEqual(entries.pan_approval_state, "time_off")
        closing.unlink()
        self.assertFalse(entries.exists())

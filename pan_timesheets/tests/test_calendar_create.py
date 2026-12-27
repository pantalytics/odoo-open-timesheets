# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from unittest.mock import patch

from odoo.exceptions import UserError

from .common import FRI, MON, THU, TUE, WED, TimesheetCase

NEXT = "2030-01-14"


class TestCalendarCreate(TimesheetCase):
    def create(self, person, *days, employee=None, calendar=True):
        """As the calendar does with the chosen days: the entries, and what the user is told."""
        said = []
        Lines = self.Line.with_user(person.user_id)
        if calendar:
            Lines = Lines.with_context(timesheet_calendar=True)
        values = [
            {
                "project_id": self.project.id,
                "task_id": self.design.id,
                "date": str(day),
                "unit_amount": 2,
                **({"employee_id": employee.id} if employee else {}),
            }
            for day in days
        ]

        def send(_user, _type, message, **_kwargs):
            said.append(message)

        with patch.object(type(self.env["res.users"]), "_bus_send", send):
            lines = Lines.create(values)
        return lines, said

    def test_several_days(self):
        """G30: an entry on each day."""
        lines, said = self.create(self.ann, MON, TUE, FRI)
        self.assertEqual(
            [str(d) for d in lines.mapped("date")], [str(MON), str(TUE), str(FRI)]
        )
        self.assertEqual(lines.employee_id, self.ann)
        self.assertEqual([message["type"] for message in said], ["success"])

    def test_approved_days(self):
        """G31: the approved days are left out and named, the others are written."""
        self.write_hours(self.ann, MON, 8)
        self.approve(self.boss, self.ann)
        lines, said = self.create(self.ann, THU, FRI, NEXT)
        self.assertEqual([str(d) for d in lines.mapped("date")], [NEXT])
        self.assertEqual(
            said[0]["message"], "Not created, already approved: 01/10/2030, 01/11/2030"
        )
        lines, said = self.create(self.ann, MON, TUE)
        self.assertFalse(lines)
        self.assertEqual(len(said), 1, "And no word about success")
        lines, said = self.create(self.boss, WED, NEXT, employee=self.ann)
        self.assertEqual(len(lines), 1)
        self.assertIn("Ann (01/09/2030)", said[0]["message"])
        with self.assertRaises(UserError):
            self.create(self.ann, MON, calendar=False)

    def test_somebody_else(self):
        """G31: nothing is told about the approval of somebody else's days."""
        self.write_hours(self.bob, MON, 8)
        self.approve(self.boss, self.bob)
        with (
            patch.object(type(self.Line), "_pan_tell_locked") as tell,
            self.assertRaises(UserError),
            self.env.cr.savepoint(),
        ):
            self.create(self.ann, MON, employee=self.bob)
        tell.assert_not_called()

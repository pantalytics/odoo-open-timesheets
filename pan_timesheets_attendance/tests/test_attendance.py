# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import json
import logging
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.addons.pan_timesheets.tests.common import FRI, MON, THU, USER, TimesheetCase
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import mute_logger

_logger = logging.getLogger(__name__)
LOGGER = "odoo.addons.pan_timesheets_attendance.models.hr_employee"


@tagged("post_install", "-at_install")
class TestAttendance(TimesheetCase):
    def setUp(self):
        super().setUp()
        self.company.pan_timer_attendance = True
        self.Timer = self.env["pan.timesheet.timer"].with_user(self.ann.user_id)

    def change(self, time, employee=None):
        """Check in or out, as the kiosk does: as superuser, for whoever stands there."""
        with freeze_time(f"2030-01-{time}"):
            public = self.env.ref("base.public_user")
            employee = (employee or self.ann).with_user(public).sudo()
            return employee.with_context(tz=False)._attendance_action_change()

    def test_in_and_out(self):
        """K24: on the project of the last entries, for the day of the employee and the hours of the attendance: 9:00
        to 13:00 without the hour of lunch."""
        self.write_hours(self.ann, THU, 1)
        self.change("11 08:00:00")
        self.assertEqual(self.Timer.get_timer()["project"]["id"], self.project.id)
        attendance = self.change("11 12:00:00")
        self.assertEqual(attendance.worked_hours, 3)
        self.assertFalse(self.Timer.get_timer())
        line = self.Line.search([("employee_id", "=", self.ann.id)], order="id")[-1]
        self.assertEqual((line.date, line.unit_amount), (FRI, 3))
        self.assertEqual(line.create_uid, self.ann.user_id)

    def test_lunch_with_another_project(self):
        """K38: lunch comes off once, also when the user changes projects in the morning or after it."""
        for day, change in (("10", "10:00:00"), ("11", "13:00:00")):
            self.change(f"{day} 07:00:00")
            with freeze_time(f"2030-01-{day} {change}"):
                timer = self.Timer.get_timer()
                self.Timer.update_timer(timer["id"], self.project.id)
                self.Timer.start_timer(self.project.id, self.build.id, seen=timer["id"])
            attendance = self.change(f"{day} 16:00:00")
            hours = self.hours(self.ann, attendance.check_in.date())
            self.assertEqual((attendance.worked_hours, len(hours)), (8, 2))
            self.assertAlmostEqual(sum(hours), 8, 2)

    def test_forgotten_check_out(self):
        """K39: the timer of yesterday waits for an answer, today is written all the same."""
        self.write_hours(self.ann, MON, 1)
        self.change("10 08:00:00")
        self.change("11 07:00:00")
        timer = self.Timer.get_timer()
        self.assertTrue(timer["paused"])
        self.change("11 08:00:00")
        attendance = self.change("11 11:00:00")
        self.assertEqual(attendance.worked_hours, 3)
        self.assertEqual(self.hours(self.ann, FRI), [3])
        self.assertEqual(self.Timer.get_timer()["id"], timer["id"])

    def forget(self):
        """In on Thursday and never out: on Friday, 8:00 in Amsterdam, that timer waits. In at 9:00."""
        self.write_hours(self.ann, MON, 1)
        self.change("10 08:00:00")
        self.change("11 07:00:00")
        self.change("11 08:00:00")
        return self.Timer.get_timer()["id"]

    def test_typed_beside_a_waiting_timer(self):
        """K42: what the user typed is not written again."""
        self.forget()
        self.write_hours(self.ann, FRI, 2)
        self.change("11 11:00:00")
        self.assertEqual(self.hours(self.ann, FRI), [2, 1])
        self.change("11 13:00:00")
        self.write_hours(self.ann, FRI, 6)
        self.change("11 14:00:00")
        self.assertEqual(self.hours(self.ann, FRI), [2, 1, 6])

    def test_not_written_is_told(self):
        """K43: the day was approved meanwhile, and no timer is left to ask it."""
        self.forget()
        self.approve(self.boss, self.ann)
        user = self.ann.user_id
        told = [("partner_ids", "in", user.partner_id.ids)]
        before = self.env["mail.message"].search(told)
        self.assertTrue(self.change("11 11:00:00").check_out)
        self.assertEqual(self.hours(self.ann, FRI), [])
        message = self.env["mail.message"].search(told) - before
        self.assertEqual(message.subject, "Hours not written")
        self.assertIn("3:00", message.body)
        self.assertIn("approved", message.body)

    def test_check_out_by_odoo(self):
        """K44: the timer ended when the attendance did, and the next day has one of its own."""
        self.write_hours(self.ann, MON, 1)
        attendance = self.change("10 08:00:00")
        attendance.check_out = "2030-01-10 11:00:00"
        self.change("11 08:00:00")
        self.assertEqual(self.hours(self.ann, THU), [3])
        self.assertFalse(self.Timer.get_timer()["paused"])
        self.change("11 10:00:00")
        self.assertEqual(self.hours(self.ann, FRI), [2])

    def test_answered_while_checked_in(self):
        """K45: a timer goes on from the check in, once the one of yesterday is answered."""
        for answer in ("stop", "discard"):
            with self.subTest(answer), self.env.cr.savepoint() as savepoint:
                old = self.forget()
                with freeze_time("2030-01-11 08:05:00"):
                    if answer == "stop":
                        shown = self.Timer.stop_timer(old, 8)["timer"]
                    else:
                        shown = self.Timer.discard_timer(old)["timer"]
                self.assertEqual((shown["seconds"], shown["paused"]), (300, False))
                self.change("11 10:00:00")
                self.assertEqual(self.hours(self.ann, FRI), [2])
                savepoint.rollback()

    def test_lunch_of_an_early_timer(self):
        """K46: started before the check in, lunch comes off too."""
        with freeze_time("2030-01-11 06:55:00"):
            self.Timer.start_timer(self.project.id)
        attendance = self.change("11 07:00:00")
        self.change("11 16:00:00")
        self.assertEqual(attendance.worked_hours, 8)
        self.assertAlmostEqual(self.hours(self.ann, FRI)[0], 8 + 5 / 60, 2)

    def test_order_clock_beside_a_waiting_timer(self):
        """K47: with Field Service, the hours of a work order are not written twice. The log says whether it was there."""
        there = "pan.fsm.clock" in self.env
        _logger.info("pan_timesheets branch: fieldservice %s", "on" if there else "off")
        if not there:
            return
        self.forget()
        user = self.ann.user_id
        user.group_ids += self.env.ref("pan_field_service.group_technician")
        person = self.env["fsm.person"].create({"partner_id": user.partner_id.id})
        ada = self.env["res.partner"].create({"name": "Ada", "is_company": True})
        location = self.env["fsm.location"].create({"name": "Ada", "owner_id": ada.id})
        order = self.env["fsm.order"].create(
            {
                "location_id": location.id,
                "person_id": person.id,
                "company_id": self.company.id,
                "scheduled_date_start": "2030-01-11 08:00:00",
            }
        )
        with freeze_time("2030-01-11 09:00:00"):
            order.with_user(user).pan_action_start()
        # Out while the clock of the order runs on.
        self.change("11 11:00:00")
        self.assertEqual(self.hours(self.ann, FRI), [1])

    def test_off(self):
        """K25: off until the company turns it on."""
        self.assertFalse(
            self.env["res.company"].create({"name": "New"}).pan_timer_attendance
        )
        self.company.pan_timer_attendance = False
        self.change("11 08:00:00")
        self.assertFalse(self.Timer.get_timer())
        self.Timer.start_timer(self.project.id)
        self.change("11 12:00:00")
        self.assertTrue(self.Timer.get_timer())

    def test_timer_that_runs(self):
        """A timer that runs at check in goes on; check out stops whatever runs."""
        timer = self.Timer.start_timer(self.project.id, self.build.id)["timer"]
        self.change("11 10:00:00")
        self.assertEqual(self.Timer.get_timer()["id"], timer["id"])
        self.change("11 11:00:00")
        self.assertEqual(self.hours(self.ann, FRI), [2])

    def test_no_project(self):
        """K26: who never wrote hours: they go to the internal project."""
        self.change("11 08:00:00")
        self.assertFalse(self.Timer.get_timer()["project"])
        self.change("11 09:00:00")
        line = self.Line.search([("employee_id", "=", self.ann.id)])
        self.assertEqual(line.project_id, self.company.internal_project_id)
        self.assertEqual((line.unit_amount, line.name), (1, "Timer without a project"))

    def test_approved_day(self):
        """K27: the attendance goes on; what cannot be written waits."""
        self.write_hours(self.ann, MON, 1)
        self.change("11 08:00:00")
        self.approve(self.boss, self.ann)
        attendance = self.change("11 10:00:00")
        self.assertEqual(attendance.worked_hours, 2)
        with freeze_time("2030-01-11 15:00:00"):
            timer = self.Timer.get_timer()
            self.assertEqual((timer["seconds"], timer["paused"]), (7200, True))
            closed = self.Timer.stop_timer(timer["id"])["closed"]
            self.assertEqual(closed["hours"], 2)
            self.Timer.discard_timer(timer["id"])
        # No timer starts on a day that is approved, and the check in is there.
        attendance = self.change("11 16:00:00")
        self.assertTrue(attendance.exists() and not attendance.check_out)
        self.assertFalse(self.Timer.get_timer())

    def test_project_closed_meanwhile(self):
        self.write_hours(self.ann, MON, 1)
        self.change("11 08:00:00")
        self.project.allow_timesheets = False
        self.assertTrue(self.change("11 10:00:00").check_out)
        self.assertTrue(self.Timer.get_timer()["paused"])

    def test_long_day(self):
        """More than 10 hours is asked later, with the hours of the attendance."""
        self.write_hours(self.ann, MON, 1)
        self.change("11 05:00:00")
        self.change("11 17:00:00")
        with freeze_time("2030-01-12 08:00:00"):
            timer = self.Timer.get_timer()
            self.assertEqual(timer["seconds"], 11 * 3600)
            self.assertTrue(self.Timer.stop_timer(timer["id"])["ask"])

    def test_nobody(self):
        """K28: without a user, or without timesheets, there is only the attendance."""
        user = self.make_user("Plain", "base.group_user")
        Employee = self.env["hr.employee"]
        for values in ({}, {"user_id": user.id}):
            employee = Employee.create(
                {"name": "Plain", "company_id": self.company.id, **values}
            )
            self.assertFalse(self.change("11 08:00:00", employee).check_out)
            self.assertTrue(self.change("11 09:00:00", employee).check_out)
        self.assertFalse(self.env["pan.timesheet.timer"].sudo().search([]))

    def test_something_wrong(self):
        """K29: whatever goes wrong in the timer, people get in and out."""
        Timer = type(self.env["pan.timesheet.timer"])
        with (
            patch.object(Timer, "start_timer", side_effect=ValueError),
            patch.object(Timer, "_end_for", side_effect=ValueError),
            mute_logger(LOGGER),
        ):
            self.assertFalse(self.change("11 08:00:00").check_out)
            self.assertTrue(self.change("11 09:00:00").check_out)

    def test_list_of_attendances(self):
        """A time that is typed afterwards starts nothing."""
        self.env["hr.attendance"].create(
            {"employee_id": self.ann.id, "check_in": "2030-01-11 07:00:00"}
        )
        self.assertFalse(self.Timer.get_timer())

    def test_report(self):
        """K35: Odoo's hours against attendance counts approved, open and timer hours alike. It has no days to come,
        so this one is in the past."""
        day = fields.Date.to_date("2024-01-10")
        with freeze_time("2024-01-10 17:00:00"):
            self.env["hr.attendance"].create(
                {
                    "employee_id": self.ann.id,
                    "check_in": "2024-01-10 08:00:00",
                    "check_out": "2024-01-10 12:00:00",
                }
            )
            self.write_hours(self.ann, day, 2)
            self.approve(self.boss, self.ann, day=day)
        self.env.flush_all()
        row = self.env["hr.timesheet.attendance.report"].search(
            [("employee_id", "=", self.ann.id), ("date", "=", day)]
        )
        self.assertEqual(
            (row.total_attendance, row.total_timesheet, row.total_difference),
            (3, 2, 1),
        )


@tagged("post_install", "-at_install")
class TestKiosk(HttpCase):
    def test_kiosk_and_top_bar(self):
        """K36: a badge at the kiosk, where nobody is logged in, and the button in the top bar."""
        company = self.env.company
        company.pan_timer_attendance = True
        user = new_test_user(self.env, "kiosk_ann", groups=USER)
        employee = self.env["hr.employee"].create(
            {"name": "Kiosk Ann", "user_id": user.id, "barcode": "KIOSK1"}
        )
        project = self.env["project.project"].create(
            {"name": "Kiosk", "privacy_visibility": "employees"}
        )
        Timer = self.env["pan.timesheet.timer"].sudo()

        def call(path, **params):
            response = self.url_open(
                path,
                data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": params}),
                headers={"Content-Type": "application/json"},
            ).json()
            self.assertNotIn("error", response)
            self.env.invalidate_all()
            return Timer.search([("user_id", "=", user.id)])

        def badge():
            return call(
                "/hr_attendance/attendance_barcode_scanned",
                token=company.attendance_kiosk_key,
                barcode="KIOSK1",
            )

        self.authenticate(None, None)
        timer = badge()
        self.assertTrue(timer)
        timer.project_id = project
        self.env.flush_all()
        self.assertFalse(badge())
        self.assertEqual(employee.attendance_state, "checked_out")
        lines = self.env["account.analytic.line"].search(
            [("project_id", "=", project.id)]
        )
        self.assertEqual(lines.employee_id, employee)
        # In the same second Odoo does not know which attendance is the last.
        attendance = employee.attendance_ids
        attendance.check_in -= timedelta(hours=1)
        attendance.check_out -= timedelta(minutes=30)
        self.env.flush_all()
        self.authenticate("kiosk_ann", "kiosk_ann")
        self.assertTrue(call("/hr_attendance/systray_check_in_out"))
        self.assertFalse(call("/hr_attendance/systray_check_in_out"))

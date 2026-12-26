# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tools import mute_logger

from ..hooks import uninstall_hook
from .common import FRI, MON, THU, USER, TimesheetCase


class TestTimer(TimesheetCase):
    def setUp(self):
        super().setUp()
        self.Timer = self.env["pan.timesheet.timer"].with_user(self.ann.user_id)

    def at(self, time):
        return freeze_time(f"2030-01-{time}")

    def start(self, **values):
        return self.Timer.start_timer(self.project.id, self.design.id, **values)

    def test_start_stop(self):
        """T01, T08: the time is that of the server, and it ends as hours."""
        timer = self.start(name="Sketch")["timer"]
        self.assertEqual(timer["project"]["name"], "Website")
        self.assertEqual(timer["seconds"], 0)
        with self.at("11 10:29:30"):
            self.assertEqual(self.Timer.get_timer()["seconds"], 89.5 * 60)
            self.assertFalse(self.Timer.stop_timer(timer["id"])["timer"])
        line = self.Line.search([("employee_id", "=", self.ann.id)])
        self.assertEqual(line.unit_amount, 1.5)
        self.assertEqual((line.date, line.name), (FRI, "Sketch"))
        self.assertEqual(line.create_uid, self.ann.user_id)
        self.assertFalse(self.Timer.get_timer())

    def test_second_timer(self):
        """T02, T03: starting another one writes the first, unless the screen did not know of it."""
        first = self.start()["timer"]
        with self.at("11 10:00:00"):
            result = self.Timer.start_timer(self.project.id, self.build.id)
            self.assertTrue(result["changed"])
            self.assertEqual(result["timer"]["id"], first["id"])
            result = self.Timer.start_timer(
                self.project.id, self.build.id, False, first["id"]
            )
        self.assertEqual(result["timer"]["task"]["name"], "Build")
        self.assertEqual(self.hours(self.ann, FRI), [1])

    def test_stop_twice(self):
        """T04: a tab that is old writes nothing."""
        timer = self.start()["timer"]
        with self.at("11 10:00:00"):
            self.Timer.stop_timer(timer["id"])
            self.assertTrue(self.Timer.stop_timer(timer["id"])["changed"])
            self.assertTrue(self.Timer.discard_timer(timer["id"])["changed"])
        self.assertEqual(self.hours(self.ann, FRI), [1])

    def test_refused(self):
        """T05: the timer runs on when its hours cannot be written."""
        timer = self.start()["timer"]
        self.write_hours(self.ann, MON, 1)
        self.approve(self.boss, self.ann)
        with (
            self.at("11 10:00:00"),
            self.assertRaises(UserError),
            self.env.cr.savepoint(),
        ):
            self.Timer.stop_timer(timer["id"])
        self.assertEqual(self.Timer.get_timer()["id"], timer["id"])
        self.week(self.boss).reopen_week(str(MON), self.ann.id)
        self.project.allow_timesheets = False
        with (
            self.at("11 10:00:00"),
            self.assertRaises(UserError),
            self.env.cr.savepoint(),
        ):
            self.Timer.stop_timer(timer["id"])
        self.assertEqual(self.Timer.get_timer()["id"], timer["id"])

    def test_without_project(self):
        """A timer can start first; it needs a project before it stops."""
        timer = self.Timer.start_timer()["timer"]
        with self.at("11 10:00:00"):
            with self.assertRaises(UserError), self.env.cr.savepoint():
                self.Timer.stop_timer(timer["id"])
            self.Timer.update_timer(timer["id"], self.project.id, False, "Call")
            self.Timer.stop_timer(timer["id"])
        self.assertEqual(self.hours(self.ann, FRI), [1])

    def test_deleted_project(self):
        """The time stays when the project goes."""
        project = self.make_project("Gone")
        timer = self.Timer.start_timer(project.id)["timer"]
        project.unlink()
        self.env.invalidate_all()
        self.assertEqual(self.Timer.get_timer()["id"], timer["id"])
        self.assertFalse(self.Timer.get_timer()["project"])

    def test_discard(self):
        """T06"""
        timer = self.start()["timer"]
        self.Timer.discard_timer(timer["id"])
        self.assertFalse(self.Timer.get_timer())
        self.assertEqual(self.hours(self.ann, FRI), [])

    def test_forgotten(self):
        """T07: asks after 10 hours, and takes the answer."""
        timer = self.start()["timer"]
        with self.at("12 08:00:00"):
            result = self.Timer.stop_timer(timer["id"])
            self.assertTrue(result["ask"])
            self.assertEqual(result["timer"]["id"], timer["id"])
            self.assertTrue(self.start(seen=timer["id"])["ask"])
            for hours in (0, -1, 25):
                with (
                    self.subTest(hours=hours),
                    self.assertRaises(UserError),
                    self.env.cr.savepoint(),
                ):
                    self.Timer.stop_timer(timer["id"], hours)
            self.Timer.stop_timer(timer["id"], 6.5)
        self.assertEqual(self.hours(self.ann, FRI), [6.5])

    def test_rounding(self):
        """T09: up to the next step, at least the minimum, never less than a minute."""
        cases = [
            # minimum, step, minutes, result
            (0, 0, 0.2, 1),
            (0, 0, 15.5, 16),
            (15, 15, 3, 15),
            (15, 15, 15, 15),
            (15, 15, 16, 30),
            (10, 15, 3, 15),
            (20, 15, 3, 30),
            (30, 0, 45, 45),
        ]
        for minimum, step, minutes, result in cases:
            with self.subTest(minimum=minimum, step=step, minutes=minutes):
                self.company.write(
                    {"pan_timer_minimum": minimum, "pan_timer_rounding": step}
                )
                timer = self.start()["timer"]
                self.env["pan.timesheet.timer"].browse(timer["id"]).started_on = (
                    fields.Datetime.now() - timedelta(minutes=minutes)
                )
                self.Timer.stop_timer(timer["id"])
                line = self.Line.search([("employee_id", "=", self.ann.id)])
                self.assertAlmostEqual(line.unit_amount * 60, result)
                line.unlink()

    def test_midnight(self):
        """T10: the day of the start, on the clock of the user."""
        with self.at("10 22:30:00"):  # 23:30 on Thursday in Amsterdam
            timer = self.start()["timer"]
        with self.at("10 23:30:00"):
            self.Timer.stop_timer(timer["id"])
        self.assertEqual(self.hours(self.ann, THU), [1])

    def test_adds_up(self):
        """The same work twice a day is one entry, unless it has a description."""
        for name in ("", "", "Call"):
            timer = self.start(name=name)["timer"]
            with self.at("11 09:30:00"):
                self.Timer.stop_timer(timer["id"])
        self.assertEqual(self.hours(self.ann, FRI), [1, 0.5])

    def test_somebody_else(self):
        """T13: nobody touches the timer of a colleague."""
        timer = self.start()["timer"]
        for person in (self.bob, self.boss, self.admin):
            theirs = self.env["pan.timesheet.timer"].with_user(person.user_id)
            self.assertFalse(theirs.get_timer())
            self.assertTrue(theirs.stop_timer(timer["id"])["changed"])
            self.assertTrue(theirs.discard_timer(timer["id"])["changed"])
            with self.assertRaises(AccessError):
                theirs.browse(timer["id"]).read(["name"])
        self.assertEqual(self.Timer.get_timer()["id"], timer["id"])

    def test_project_out_of_reach(self):
        private = self.make_project("Secret", privacy_visibility="followers")
        with self.assertRaises(AccessError):
            self.Timer.start_timer(private.id)

    def test_no_employee(self):
        user = self.make_user("Nobody", USER)
        with self.assertRaises(UserError):
            self.env["pan.timesheet.timer"].with_user(user).start_timer(self.project.id)

    def test_uninstall(self):
        """X03: the hours of running timers are written, one that cannot be is no reason to stop."""
        self.start()
        self.env["pan.timesheet.timer"].with_user(self.bob.user_id).start_timer()
        with (
            self.at("11 10:00:00"),
            mute_logger("odoo.addons.pan_timesheets.hooks"),
        ):
            uninstall_hook(self.env)
        self.assertEqual(self.hours(self.ann, FRI), [1])
        self.assertEqual(self.hours(self.bob, FRI), [])

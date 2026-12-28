# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.addons.pan_timesheets.tests.common import FRI, MON, THU, TimesheetCase
from odoo.exceptions import UserError
from odoo.tests import tagged


@tagged("post_install", "-at_install")
class TestTimeControl(TimesheetCase):
    def setUp(self):
        super().setUp()
        self.Timer = self.env["pan.timesheet.timer"].with_user(self.ann.user_id)
        self.mine = self.design.with_user(self.ann.user_id)

    def at(self, time):
        return freeze_time(f"2030-01-{time}")

    def running(self):
        """The OCA's timer: an entry of 0 hours with a start."""
        return self.write_hours(
            self.ann, FRI, 0, name="Theirs", date_time="2030-01-11 08:00:00"
        ).with_user(self.ann.user_id)

    def test_one_timer(self):
        """K20: nothing starts a second one, on a task, a project or an entry."""
        line = self.write_hours(self.ann, MON, 2).with_user(self.ann.user_id)
        project = self.project.with_user(self.ann.user_id)
        for record in (self.mine, project, line):
            self.assertFalse(record.show_time_control)

    def test_running(self):
        """K21: theirs that runs can be stopped, and ours leaves it alone."""
        theirs = self.running()
        self.assertEqual(self.mine.show_time_control, "stop")
        self.assertEqual(theirs.show_time_control, "stop")
        timer = self.Timer.start_timer(self.project.id, self.design.id)["timer"]
        with self.at("11 09:30:00"):
            self.Timer.stop_timer(timer["id"])
        self.assertEqual(self.hours(self.ann, FRI), [0, 0.5])
        with self.at("11 10:00:00"):
            theirs.with_context(stop_dt=fields.Datetime.now()).button_end_work()
        self.assertEqual(self.hours(self.ann, FRI), [2, 0.5])
        self.env.invalidate_all()
        self.assertFalse(self.mine.show_time_control)

    def test_start_time(self):
        """K22: our hours have the time they started, and keep the day somebody chose."""
        timer = self.Timer.start_timer(self.project.id, name="Ours")["timer"]
        with self.at("11 10:00:00"):
            self.Timer.stop_timer(timer["id"])
        line = self.Line.search([("name", "=", "Ours")])
        self.assertEqual(
            (line.date, str(line.date_time), str(line.date_time_end)),
            (FRI, "2030-01-11 09:00:00", "2030-01-11 10:00:00"),
        )
        timer = self.Timer.start_timer(self.project.id, name="Other day")["timer"]
        with self.at("11 10:00:00"):
            self.Timer.stop_timer(timer["id"], 1, str(THU))
        self.assertEqual(self.Line.search([("name", "=", "Other day")]).date, THU)

    def test_after_midnight(self):
        """The day is that of the user, with a start that is still the day before in UTC."""
        with self.at("10 23:30:00"):
            timer = self.Timer.start_timer(self.project.id, name="Night")["timer"]
        with self.at("11 01:00:00"):
            self.Timer.stop_timer(timer["id"])
        line = self.Line.search([("name", "=", "Night")])
        self.assertEqual((line.date, line.unit_amount), (FRI, 1.5))

    def test_start_time_into_an_approved_day(self):
        """The OCA takes the day from the start time: that moves hours too."""
        self.write_hours(self.ann, MON, 4)
        self.approve(self.boss, self.ann)
        line = self.write_hours(self.ann, MON + timedelta(days=8), 8)
        mine = line.with_user(self.ann.user_id)
        with self.assertRaisesRegex(UserError, "approved"), self.env.cr.savepoint():
            mine.write({"date_time": f"{MON} 09:00:00"})
        mine.write({"date_time": f"{MON + timedelta(days=9)} 09:00:00"})
        self.assertEqual(line.date, MON + timedelta(days=9))

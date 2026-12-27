# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import FRI, MON, THU, TUE, WED, TimesheetCase

_logger = logging.getLogger(__name__)


class TestTimerClock(TimesheetCase):
    def setUp(self):
        super().setUp()
        self.Timer = self.env["pan.timesheet.timer"].with_user(self.ann.user_id)

    def at(self, time):
        return freeze_time(f"2030-01-{time}")

    def default(self):
        return (self.Timer.get_default_project() or {}).get("id")

    def test_default_project(self):
        """K01: the most used of the last five entries, the latest of two that are equal."""
        self.assertFalse(self.default())
        other = self.make_project("Other")
        task = other.task_ids.create({"name": "Call", "project_id": other.id})
        self.write_hours(self.ann, MON, 1)
        self.write_hours(self.bob, THU, 1, task)
        self.assertEqual(self.default(), self.project.id)
        self.write_hours(self.ann, TUE, 1, task)
        self.assertEqual(self.default(), other.id)
        for _number in range(3):
            self.write_hours(self.ann, WED, 1)
        self.write_hours(self.ann, THU, 1, task)
        self.assertEqual(self.default(), self.project.id)
        # Not older ones, no empty ones and no plans.
        for _number in range(2):
            self.write_hours(self.ann, THU, 1, task)
        self.write_hours(self.ann, FRI, 0)
        self.write_hours(self.ann, FRI + timedelta(days=1), 1)
        self.assertEqual(self.default(), other.id)
        other.allow_timesheets = False
        self.assertEqual(self.default(), self.project.id)

    def test_default_project_refused(self):
        """Nobody without timesheets asks for it."""
        user = self.make_user("Nobody", "base.group_user")
        with self.assertRaises(AccessError):
            self.Timer.with_user(user).get_default_project()

    def test_ended(self):
        """K12: what else begins stops the timer, and its hours are written."""
        self.Timer.start_timer(self.project.id)
        with self.at("11 10:00:00"):
            self.assertTrue(self.Timer.sudo()._end_for(self.ann.user_id))
            self.assertTrue(self.Timer.sudo()._end_for(self.ann.user_id))
        self.assertEqual(self.hours(self.ann, FRI), [1])
        self.assertFalse(self.Timer.get_timer())

    def test_ended_waits(self):
        """K13: what cannot be written waits for its user, and does not grow."""
        timer = self.Timer.start_timer()["timer"]
        self.assertFalse(timer["paused"])
        with self.at("11 10:30:00"):
            self.assertFalse(self.Timer.sudo()._end_for(self.ann.user_id))
        with self.at("12 09:00:00"):
            self.assertFalse(self.Timer.sudo()._end_for(self.ann.user_id))
            shown = self.Timer.get_timer()
            self.assertEqual((shown["seconds"], shown["paused"]), (5400, True))
            self.Timer.update_timer(timer["id"], self.project.id)
            self.assertFalse(self.Timer.stop_timer(timer["id"])["ask"])
        self.assertEqual(self.hours(self.ann, FRI), [1.5])

    def test_ended_on_approved_day(self):
        timer = self.Timer.start_timer(self.project.id)["timer"]
        self.write_hours(self.ann, MON, 1)
        self.approve(self.boss, self.ann)
        with self.at("11 10:00:00"):
            self.assertFalse(self.Timer.sudo()._end_for(self.ann.user_id))
        with self.at("11 12:00:00"):
            closed = self.Timer.stop_timer(timer["id"])["closed"]
            self.assertEqual(closed["hours"], 1)
            self.Timer.stop_timer(timer["id"], closed["hours"], closed["nearest"])
        self.assertEqual(self.hours(self.ann, FRI), [])

    def test_ended_after_a_long_time(self):
        self.Timer.start_timer(self.project.id)
        with self.at("11 20:00:00"):
            self.assertFalse(self.Timer.sudo()._end_for(self.ann.user_id))
        self.assertEqual(self.hours(self.ann, FRI), [])

    def test_wrong_source(self):
        """Only what a module names, over RPC too."""
        for source in (
            {"model": "res.users", "id": self.admin.user_id.id},
            {"model": "project.task", "id": self.design.id},
            {"model": "helpdesk.ticket", "id": "1"},
        ):
            with self.subTest(source=source), self.assertRaises(UserError):
                self.Timer.start_timer(source=source)
        self.assertFalse(self.Timer.get_timer())

    def test_entry_without_hours(self):
        """K23: an entry of 0 hours is a running timer of another app: it stays when another one is changed."""
        week = self.week(self.ann)
        running = self.write_hours(self.ann, FRI, 0)
        timer = self.Timer.start_timer(self.project.id, self.design.id)["timer"]
        with self.at("11 10:00:00"):
            self.Timer.stop_timer(timer["id"])
        self.assertEqual(self.hours(self.ann, FRI), [0, 1])
        data = week.get_week(False, str(FRI))
        row = next(r for r in data["rows"] if r["task"]["id"] == self.design.id)
        cell = row["cells"][str(FRI)]
        lines = [
            {"id": line["id"], "value": line["value"] * 2, "name": ""}
            for line in cell["lines"]
        ]
        self.save(self.ann, self.ann, MON, 1)
        week.save_cell(
            self.ann.id,
            self.project.id,
            self.design.id,
            str(FRI),
            cell["seen"],
            lines,
        )
        self.assertTrue(running.exists())
        self.assertEqual(self.hours(self.ann, FRI), [0, 2])
        # And it goes when somebody deletes it.
        data = week.get_week(False, str(FRI))
        row = next(r for r in data["rows"] if r["task"]["id"] == self.design.id)
        cell = row["cells"][str(FRI)]
        week.save_cell(
            self.ann.id, self.project.id, self.design.id, str(FRI), cell["seen"], []
        )
        self.assertEqual(self.hours(self.ann, FRI), [])

    def test_step(self):
        """K04: a quarter, or the step of the company, in its unit."""
        week = self.week(self.ann)
        self.assertEqual(week.get_week()["step"], 0.25)
        self.company.pan_timer_rounding = 6
        self.assertEqual(week.get_week()["step"], 0.1)
        self.company.timesheet_encode_uom_id = self.env.ref("uom.product_uom_day")
        self.assertAlmostEqual(week.get_week()["step"], 0.0125)


@tagged("post_install", "-at_install")
class TestFieldService(TimesheetCase):
    """K30 to K34. Field Service is not in our CI: these say in the log whether it was there."""

    def setUp(self):
        super().setUp()
        self.Timer = self.env["pan.timesheet.timer"].with_user(self.ann.user_id)
        self.has_clock = "pan.fsm.clock" in self.env
        if not self.has_clock:
            return
        user = self.ann.user_id
        user.group_ids += self.env.ref("pan_field_service.group_technician")
        person = self.env["fsm.person"].create({"partner_id": user.partner_id.id})
        customer = self.env["res.partner"].create(
            {"name": "Ada", "is_company": True, "company_id": False}
        )
        location = self.env["fsm.location"].create(
            {"name": "Ada", "owner_id": customer.id}
        )
        self.order = self.env["fsm.order"].create(
            {
                "location_id": location.id,
                "person_id": person.id,
                "company_id": self.company.id,
                "scheduled_date_start": "2030-01-11 08:00:00",
            }
        )

    def at(self, time):
        """Python's clock, and that of the database for when a line is made."""
        self.env.cr._now = fields.Datetime.to_datetime(f"2030-01-{time}")
        self.addCleanup(setattr, self.env.cr, "_now", None)
        return freeze_time(f"2030-01-{time}")

    def on_order(self, action, time):
        order = self.order.with_user(self.ann.user_id)
        with self.at(time):
            getattr(order, f"pan_action_{action}")()

    def is_there(self):
        state = "on" if self.has_clock else "off"
        _logger.info("pan_timesheets branch: fieldservice %s", state)
        return self.has_clock

    def test_both_clocks(self):
        """K30: 9:00 to 13:00 with the clock of an order from 10:00 to 12:00 is two and two, not four and two."""
        if not self.is_there():
            return
        timer = self.Timer.start_timer(self.project.id)["timer"]
        self.on_order("start", "11 10:00:00")
        with self.at("11 11:00:00"):
            shown = self.Timer.get_timer()
            self.assertEqual((shown["seconds"], shown["paused"]), (3600, True))
        self.on_order("stop", "11 12:00:00")
        with self.at("11 13:00:00"):
            shown = self.Timer.get_timer()
            self.assertEqual((shown["seconds"], shown["paused"]), (7200, False))
            self.Timer.stop_timer(timer["id"])
        self.assertEqual(sorted(self.hours(self.ann, FRI)), [2, 2])

    def test_stopped_while_the_other_runs(self):
        """K31"""
        if not self.is_there():
            return
        timer = self.Timer.start_timer(self.project.id)["timer"]
        self.on_order("start", "11 10:00:00")
        with self.at("11 12:00:00"):
            self.Timer.stop_timer(timer["id"])
            self.assertEqual(self.hours(self.ann, FRI), [1])
            with self.assertRaisesRegex(UserError, "Stop it first"):
                self.Timer.start_timer(self.project.id)
        self.on_order("stop", "11 12:00:00")
        self.assertEqual(sorted(self.hours(self.ann, FRI)), [1, 2])

    def test_approved(self):
        """K32: approved hours lock the time on the order too."""
        if not self.is_there():
            return
        self.on_order("start", "11 07:00:00")
        self.on_order("stop", "11 09:00:00")
        self.approve(self.boss, self.ann)
        line = self.Line.search([("employee_id", "=", self.ann.id)])
        self.assertEqual(line.pan_approval_state, "approved")
        for change in (
            lambda: line.write({"unit_amount": 3}),
            lambda: line.unlink(),
            lambda: self.order.write({"pan_duration": 3}),
            lambda: self.order.write({"pan_duration": 1}),
        ):
            with self.assertRaises(UserError), self.env.cr.savepoint():
                change()
        self.assertEqual((line.unit_amount, self.order.pan_duration), (2, 2))

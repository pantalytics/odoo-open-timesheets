# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging

from odoo.exceptions import AccessError, UserError
from odoo.tests import Form

from .common import MON, TUE, WED, TimesheetCase

_logger = logging.getLogger(__name__)


class TestMerge(TimesheetCase):
    def setUp(self):
        super().setUp()
        self.one = self.write_hours(self.ann, MON, 2, name="Sketch")
        self.two = self.write_hours(self.ann, TUE, 3, self.build, name="Call")

    def start(self, lines, person=None):
        lines = lines.with_user((person or self.ann).user_id)
        action = lines.action_pan_merge()
        return (
            self.env[action["res_model"]].with_env(lines.env).browse(action["res_id"])
        )

    def assertRefused(self, lines, words, person=None):
        before = lines.mapped("unit_amount")
        with self.assertRaisesRegex(UserError, words), self.env.cr.savepoint():
            self.start(lines, person)
        self.assertEqual(lines.mapped("unit_amount"), before)

    def test_merge(self):
        """G20: the sum on the last day, where most of it was, with every description once."""
        three = self.write_hours(self.ann, TUE, 1, name="Call")
        wizard = self.start(self.one | self.two | three)
        self.assertEqual((wizard.unit_amount, wizard.date), (6, TUE))
        self.assertEqual((wizard.task_id, wizard.name), (self.build, "Sketch, Call"))
        wizard.action_merge()
        left = self.Line.search([("employee_id", "=", self.ann.id)])
        self.assertEqual(left, self.two)
        self.assertEqual((left.unit_amount, left.name), (6, "Sketch, Call"))
        self.assertEqual((left.date, left.task_id), (TUE, self.build))
        self.assertEqual(self.build.effective_hours, 6)
        self.assertEqual(self.design.effective_hours, 0)

    def test_somewhere_else(self):
        """G20: another day, project and description, chosen in the form."""
        other = self.make_project("Other")
        wizard = self.start(self.one | self.two)
        with Form(wizard) as form:
            form.project_id = other
            self.assertFalse(form.task_id)
            form.date = WED
            form.name = ""
        wizard.action_merge()
        [line] = self.Line.search([("employee_id", "=", self.ann.id)])
        self.assertEqual((line.project_id, line.task_id.id), (other, False))
        self.assertEqual((line.date, line.name, line.unit_amount), (WED, "/", 5))

    def test_refused(self):
        """G21: one entry, another employee's, and approved ones."""
        self.assertRefused(self.one, "at least two")
        his = self.write_hours(self.bob, MON, 1)
        self.assertRefused(self.one | his, "different employees", self.boss)
        with self.assertRaises(AccessError):
            self.start(his | self.write_hours(self.bob, MON, 1), self.ann)
        self.one.with_user(self.boss.user_id)._pan_approve()
        self.assertRefused(self.one | self.two, "are approved")

    def test_not_into_an_approved_day(self):
        """G21: the week was approved after the screen was opened, or is the day that is chosen."""
        wizard = self.start(self.one | self.two)
        self.approve(self.boss, self.ann)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            wizard.action_merge()
        self.assertEqual(self.hours(self.ann, MON), [2])
        later = self.write_hours(self.ann, "2030-01-14", 1) | self.write_hours(
            self.ann, "2030-01-15", 1
        )
        wizard = self.start(later)
        wizard.date = MON
        with self.assertRaisesRegex(UserError, "are approved"), self.env.cr.savepoint():
            wizard.action_merge()
        self.assertEqual(len(later.exists()), 2)

    def test_as_seen(self):
        """G22: changed since, or merged already: nothing happens."""
        wizard = self.start(self.one | self.two)
        self.one.unit_amount = 4
        with self.assertRaisesRegex(UserError, "changed meanwhile"):
            wizard.action_merge()
        self.assertEqual(self.hours(self.ann, MON), [4])
        wizard = self.start(self.one | self.two)
        wizard.action_merge()
        with self.assertRaisesRegex(UserError, "changed meanwhile"):
            wizard.action_merge()
        self.assertEqual(self.hours(self.ann, TUE), [7])

    def test_project_out_of_reach(self):
        """G21: what somebody sends over RPC is checked as in the week."""
        private = self.make_project("Secret", privacy_visibility="followers")
        wizard = self.start(self.one | self.two)
        wizard.sudo().write({"project_id": private.id, "task_id": False})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            wizard.action_merge()
        other = self.make_project("Other")
        wizard = self.start(self.one | self.two)
        wizard.sudo().write({"project_id": other.id, "task_id": self.design.id})
        with self.assertRaises(UserError), self.env.cr.savepoint():
            wizard.action_merge()

    def test_links_of_other_modules(self):
        """G21: entries of two tickets are not one."""
        if "ticket_id" not in self.Line._fields:
            _logger.info("Not run without helpdesk_mgmt_timesheet")
            return
        self.assertIn("ticket_id", self.Line._pan_get_merge_fields())
        ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "Ticket",
                "description": "Ticket",
                "project_id": self.project.id,
            }
        )
        self.one.sudo().ticket_id = ticket
        self.assertRefused(self.one | self.two, "differ in")

    def test_time_off(self):
        """G21"""
        if "holiday_id" not in self.Line._fields:
            _logger.info("Not run without project_timesheet_holidays")
            return
        from ..models.guard import own

        own(self.one).write({"pan_approval_state": "time_off"})
        self.assertRefused(self.one | self.two, "Time off", self.admin)

    def test_a_dialog_of_somebody_else(self):
        """What somebody is about to agree to is not for another to see or change."""
        wizard = self.start(self.one | self.two)
        other = wizard.with_user(self.boss.user_id)
        with self.assertRaises(AccessError):
            other.read(["name"])
        with self.assertRaises(AccessError):
            other.write({"name": "Not me"})
        action = (self.one | self.two).with_user(self.boss.user_id).action_pan_approve()
        approve = self.env[action["res_model"]].browse(action["res_id"])
        with self.assertRaises(AccessError):
            approve.with_user(self.ann.user_id).write({"seen": "x"})

    def test_hours_of_others_stay_unknown(self):
        """A dialog that is not saved yet says nothing about an entry its user cannot read."""
        line = self.write_hours(self.bob, MON, 7)
        Merge = self.env["pan.timesheet.merge"].with_user(self.ann.user_id)
        spec = {"unit_amount": {}, "employee_id": {}, "line_ids": {}}
        with self.assertRaises(AccessError):
            Merge.onchange({"line_ids": [[4, line.id]]}, ["line_ids"], spec)

    def test_not_more_than_a_day(self):
        """G24: a week of entries does not become one day of forty hours. What was too much already may be merged."""
        lines = self.one | self.two
        lines.write({"unit_amount": 11})
        self.write_hours(self.ann, TUE, 3)
        wizard = self.start(lines)
        with self.assertRaisesRegex(UserError, "24 hours"), self.env.cr.savepoint():
            wizard.action_merge()
        wizard.date = WED
        wizard.action_merge()
        self.assertEqual(self.hours(self.ann, WED), [22])
        more = self.write_hours(self.ann, WED, 8)
        self.start(self.Line.browse(lines.exists().ids) | more).action_merge()
        self.assertEqual(self.hours(self.ann, WED), [30])

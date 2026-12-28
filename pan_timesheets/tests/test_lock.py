# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form

from ..models.guard import KEY
from .common import ADMINISTRATOR, MON, TUE, TimesheetCase

NEXT = "2030-01-14"


class TestLock(TimesheetCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.line = cls.write_hours(cls.ann, MON, 8)
        cls.open = cls.write_hours(cls.ann, NEXT, 8)
        row = next(
            row
            for row in cls.env["pan.timesheet.week"]
            .with_user(cls.boss.user_id)
            .get_team(str(MON))["people"]
            if row["id"] == cls.ann.id
        )
        cls.env["pan.timesheet.week"].with_user(cls.boss.user_id).approve_week(
            str(MON), [{"id": row["id"], "seen": row["seen"]}]
        )

    def test_change_and_delete(self):
        """L01, L06: nobody, whatever they may otherwise do, and not our own code with superuser rights."""
        users = [person.user_id for person in (self.ann, self.boss, self.admin)]
        envs = [self.line.with_user(user) for user in users] + [self.line.sudo()]
        for line in envs:
            for values in (
                {"unit_amount": 1},
                {"date": TUE},
                {"name": "Else"},
                {"task_id": self.build.id},
                {"employee_id": self.bob.id},
                {"project_id": False},
            ):
                with (
                    self.subTest(uid=line.env.uid, su=line.env.su, values=values),
                    self.assertRaises(UserError),
                    self.env.cr.savepoint(),
                ):
                    line.write(values)
            with (
                self.subTest(uid=line.env.uid),
                self.assertRaises(UserError),
                self.env.cr.savepoint(),
            ):
                line.unlink()
        self.assertEqual(self.line.unit_amount, 8)

    def test_add_and_move(self):
        """L02: no hours come in, on a new line or an old one."""
        for person in (self.ann, self.boss, self.admin):
            with (
                self.subTest(person=person.name),
                self.assertRaises(UserError),
                self.env.cr.savepoint(),
            ):
                self.Line.with_user(person.user_id).create(
                    {
                        "employee_id": self.ann.id,
                        "project_id": self.project.id,
                        "date": TUE,
                        "unit_amount": 1,
                    }
                )
        with self.assertRaises(UserError), self.env.cr.savepoint():
            self.open.with_user(self.ann.user_id).date = TUE
        theirs = self.write_hours(self.bob, TUE, 1)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            theirs.with_user(self.boss.user_id).employee_id = self.ann
        with self.assertRaises(UserError):
            self.save(self.ann, self.ann, TUE, 1)
        with self.assertRaises(UserError):
            self.save(self.ann, self.ann, MON, 1)

    def test_task_form(self):
        """L03: the same in the list on a task."""
        user = self.ann.user_id
        task = self.design.with_user(user)
        with (
            self.assertRaises(UserError),
            self.env.cr.savepoint(),
            Form(task) as form,
            form.timesheet_ids.new() as line,
        ):
            line.date = TUE
            line.unit_amount = 1
            line.employee_id = self.ann.with_user(user)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            task.write({"timesheet_ids": [(1, self.line.id, {"unit_amount": 1})]})
        with self.assertRaises(UserError), self.env.cr.savepoint():
            task.write({"timesheet_ids": [(2, self.line.id)]})
        self.assertTrue(self.line.with_user(user).readonly_timesheet)

    def test_import(self):
        """L04: a file with one line in an approved week and one in an open week."""
        Line = self.Line.with_user(self.ann.user_id).with_context(import_file=True)
        fields = ["date", "project_id/.id", "name", "unit_amount"]
        project = str(self.project.id)
        result = Line.load(
            fields,
            [[NEXT, project, "Good", "1"], [str(TUE), project, "Late", "1"]],
        )
        self.assertFalse(result["ids"])
        self.assertIn("approved", result["messages"][0]["message"])
        self.assertFalse(self.Line.search([("name", "in", ("Good", "Late"))]))
        self.assertTrue(Line.load(fields, [[NEXT, project, "Good", "1"]])["ids"])

    def test_state_by_hand(self):
        """L05: nobody writes who approved, at create, later, in a default or with our key."""
        user = self.make_user("Root", f"{ADMINISTRATOR},base.group_system")
        for values in (
            {"pan_approval_state": "approved"},
            {"pan_approved_by_id": user.id},
            {"pan_approved_on": "2030-01-01"},
        ):
            for env in (self.open.with_user(user), self.open.sudo()):
                with (
                    self.subTest(values=values, su=env.env.su),
                    self.assertRaises(AccessError),
                    self.env.cr.savepoint(),
                ):
                    env.write(values)
                with (
                    self.subTest(values=values, su=env.env.su),
                    self.assertRaises(AccessError),
                    self.env.cr.savepoint(),
                ):
                    env.create(
                        {
                            "employee_id": self.ann.id,
                            "project_id": self.project.id,
                            "date": NEXT,
                            **values,
                        }
                    )
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            self.Line.with_user(self.ann.user_id).with_context(
                default_pan_approval_state="approved"
            ).create({"project_id": self.project.id, "date": NEXT})
        for key in (True, 1, "own", {}):
            with (
                self.subTest(key=key),
                self.assertRaises(UserError),
                self.env.cr.savepoint(),
            ):
                self.line.with_context(**{KEY: key}).unit_amount = 1
        period = self.env["pan.timesheet.approval"].search(
            [("employee_id", "=", self.ann.id)]
        )
        for method, args in (
            ("write", [{"reopened_on": "2030-01-01"}]),
            ("unlink", []),
        ):
            with self.subTest(method=method), self.assertRaises(AccessError):
                getattr(period.with_user(user), method)(*args)

    def test_task_moves(self):
        """L07: approved hours stay on the project they were made for, open hours go along."""
        other = self.make_project("Other")
        self.design.project_id = other
        self.env.flush_all()
        self.assertEqual(self.line.project_id, self.project)
        self.assertEqual(self.open.project_id, other)

    def test_copy(self):
        """L08"""
        copy = self.line.copy({"date": NEXT})
        self.assertEqual(copy.pan_approval_state, "open")
        self.assertFalse(copy.pan_approved_by_id)
        with self.assertRaises(UserError):
            self.line.copy()

    def test_delete_employee(self):
        """L09"""
        with self.assertRaises(UserError):
            self.ann.unlink()
        self.ann.active = False

    def test_other_analytic_lines(self):
        """Lines that are no timesheets are not ours."""
        line = self.Line.create({"name": "Cost", "amount": 5, "date": MON})
        line.amount = 6
        line.unlink()

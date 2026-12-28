# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import threading
import uuid
from datetime import timedelta

from odoo import SUPERUSER_ID, api, fields
from odoo.modules.registry import DummyRLock, Registry
from odoo.service.model import retrying
from odoo.sql_db import db_connect
from odoo.tests import BaseCase, get_db_name, tagged
from odoo.tools import mute_logger

from .common import APPROVER, USER

WEEK = "pan.timesheet.week"
TIMER = "pan.timesheet.timer"
LINE = "account.analytic.line"


@tagged("post_install", "-at_install")
class TestConcurrent(BaseCase):
    """Two people, two tabs or two jobs at the same moment, each in a transaction of its own that is committed, as
    a test in one transaction proves nothing about that. What is made here is removed at the end."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dbname = get_db_name()
        cls.registry = Registry(cls.dbname)
        # The tests run while the registry is locked by the thread that loads it; ours are other threads.
        lock = Registry._lock
        Registry._lock = DummyRLock()
        cls.addClassCleanup(setattr, Registry, "_lock", lock)

    def setUp(self):
        super().setUp()
        self.name = f"concurrent {uuid.uuid4()}"
        self.addCleanup(self.clean)
        self.today = str(fields.Date.today())
        with self.transaction() as env:
            company = env["res.company"].create({"name": self.name})
            env.user.company_ids |= company
            self.company_id = company.id
            users = env["res.users"].create(
                [
                    {
                        "name": f"{self.name} {name}",
                        "login": f"{self.name} {name}",
                        "email": f"{name}@{self.name.replace(' ', '')}.example.com",
                        "company_id": company.id,
                        "company_ids": [(6, 0, company.ids)],
                        "group_ids": [(6, 0, env.ref(group).ids)],
                    }
                    for name, group in (("ann", USER), ("boss", APPROVER))
                ]
            )
            self.ann_uid, self.boss_uid = users.ids
            ann, boss = env["hr.employee"].create(
                [
                    {
                        "name": user.name,
                        "user_id": user.id,
                        "company_id": company.id,
                        "date_version": "2020-01-01",
                        "contract_date_start": "2020-01-01",
                    }
                    for user in users
                ]
            )
            ann.parent_id = boss
            self.ann_id = ann.id
            self.project_id = (
                env["project.project"]
                .create(
                    {
                        "name": self.name,
                        "company_id": company.id,
                        "privacy_visibility": "employees",
                    }
                )
                .id
            )

    def transaction(self, uid=SUPERUSER_ID):
        return _Transaction(
            self.registry, self.dbname, uid, getattr(self, "company_id", None)
        )

    def clean(self):
        with self.transaction() as env:
            company = env["res.company"].browse(self.company_id)
            company.pan_remind_employee = False
            env["mail.mail"].search(
                [("email_to", "like", self.name.replace(" ", ""))]
            ).unlink()
            env[TIMER].search([("employee_id", "=", self.ann_id)]).unlink()
            env[WEEK].reopen_week(self.today, self.ann_id)
            env[LINE].search([("company_id", "=", company.id)]).unlink()
            project = env["project.project"].browse(self.project_id)
            account = project.account_id
            project.unlink()
            account.unlink()
            employees = (
                env["hr.employee"]
                .with_context(active_test=False)
                .search([("company_id", "=", company.id)])
            )
            resources = employees.resource_id
            employees.unlink()
            resources.exists().unlink()
            users = env["res.users"].browse([self.ann_uid, self.boss_uid])
            partners = users.partner_id
            users.unlink()
            partners.unlink()
            company.active = False
            company.name = f"{self.name} (test, archived)"

    def together(self, *functions):
        """Run each in its own thread and transaction, all at the same moment, with the retries a request gets.

        Every one has read the database before any of them writes, or the second would simply come after the first.
        """
        barrier = threading.Barrier(len(functions))
        results = [None] * len(functions)

        def run(index, uid, function):
            with self.transaction(uid) as env:
                env.cr.execute("SELECT count(*) FROM pan_timesheet_lock")
                barrier.wait(20)
                try:
                    results[index] = retrying(lambda: function(env), env)
                except Exception as error:  # noqa: BLE001 - the test looks at it
                    env.cr.rollback()
                    results[index] = error

        threads = [
            threading.Thread(target=run, args=(n, *function))
            for n, function in enumerate(functions)
        ]
        with (
            mute_logger("odoo.service.model"),
            self.assertNoLogs("odoo.sql_db", "ERROR"),
        ):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(60)
        for result in results:
            if isinstance(result, Exception) and type(result).__name__ != "UserError":
                raise result
        return results

    def save(self, value, seen=None):
        def function(env):
            week = env[WEEK].get_week(self.ann_id, self.today)
            return env[WEEK].save_cell(
                self.ann_id,
                self.project_id,
                False,
                self.today,
                seen or week["empty"],
                [{"value": value}],
            )

        return function

    def state(self):
        """The hours of Ann today, with their state, and whether the day is closed."""
        with self.transaction() as env:
            lines = env[LINE].search([("employee_id", "=", self.ann_id)], order="id")
            day = fields.Date.to_date(self.today)
            closed = env["pan.timesheet.approval"]._search_closed(
                env["hr.employee"].browse(self.ann_id), day, day
            )
            return [
                (line.unit_amount, line.pan_approval_state) for line in lines
            ], bool(closed)

    def test_same_cell(self):
        """W11: one is saved, the other hears that it changed."""
        results = self.together(
            (self.ann_uid, self.save(3)), (self.ann_uid, self.save(5))
        )
        self.assertEqual(sorted(r["changed"] for r in results), [False, True])
        lines, _closed = self.state()
        self.assertEqual(len(lines), 1)
        self.assertIn(lines[0][0], (3, 5))

    def test_merge_twice(self):
        """G22: the hours once, whoever is first."""
        with self.transaction() as env:
            env[LINE].create(
                [
                    {
                        "employee_id": self.ann_id,
                        "project_id": self.project_id,
                        "date": self.today,
                        "unit_amount": hours,
                    }
                    for hours in (2, 3)
                ]
            )

        def start(uid):
            with self.transaction(uid) as env:
                lines = env[LINE].search([("employee_id", "=", self.ann_id)])
                return lines.action_pan_merge()["res_id"]

        def merge(wizard_id):
            return lambda env: (
                env["pan.timesheet.merge"].browse(wizard_id).action_merge()
            )

        results = self.together(
            *((uid, merge(start(uid))) for uid in (self.ann_uid, self.boss_uid))
        )
        refused = [result for result in results if isinstance(result, Exception)]
        self.assertEqual(len(refused), 1)
        self.assertEqual(self.state(), ([(5, "open")], False))

    def test_merge_and_approve(self):
        """G22: never approved hours that were not seen."""
        with self.transaction() as env:
            for hours in (2, 3):
                env[LINE].create(
                    {
                        "employee_id": self.ann_id,
                        "project_id": self.project_id,
                        "date": self.today,
                        "unit_amount": hours,
                    }
                )
        with self.transaction(self.ann_uid) as env:
            wizard_id = (
                env[LINE]
                .search([("employee_id", "=", self.ann_id)])
                .action_pan_merge()["res_id"]
            )

        def approve(env):
            people = env[WEEK].get_team(self.today)["people"]
            [ann] = [row for row in people if row["id"] == self.ann_id]
            return env[WEEK].approve_week(
                self.today, [{"id": self.ann_id, "seen": ann["seen"]}]
            )

        self.together(
            (
                self.ann_uid,
                lambda env: env["pan.timesheet.merge"].browse(wizard_id).action_merge(),
            ),
            (self.boss_uid, approve),
        )
        lines, closed = self.state()
        self.assertTrue(closed)
        self.assertEqual({state for __, state in lines}, {"approved"})
        self.assertEqual(sum(hours for hours, __ in lines), 5)

    def test_copy_twice(self):
        """W08"""
        day = fields.Date.to_date(self.today)
        with self.transaction() as env:
            env["hr.employee"].browse(self.ann_id).resource_calendar_id = False
            env[LINE].create(
                {
                    "employee_id": self.ann_id,
                    "project_id": self.project_id,
                    "date": day - timedelta(days=7),
                    "unit_amount": 4,
                }
            )

        def copy(env):
            return env[WEEK].copy_last_week(self.ann_id, self.today)

        results = self.together((self.ann_uid, copy), (self.ann_uid, copy))
        self.assertEqual(sorted(r["copied"] for r in results), [0, 1])

    def test_approve_and_type(self):
        """A07: either the approval saw the hours, or they are not in, or nothing is approved."""
        with self.transaction(self.ann_uid) as env:
            self.save(2)(env)
        with self.transaction(self.boss_uid) as env:
            team = env[WEEK].get_team(self.today)["people"]
            seen = next(row["seen"] for row in team if row["id"] == self.ann_id)

        def approve(env):
            return env[WEEK].approve_week(
                self.today, [{"id": self.ann_id, "seen": seen}]
            )

        def add(env):
            return (
                env[LINE]
                .create(
                    {
                        "employee_id": self.ann_id,
                        "project_id": self.project_id,
                        "date": self.today,
                        "unit_amount": 7,
                    }
                )
                .id
            )

        for _round in range(5):
            approved, added = self.together(
                (self.boss_uid, approve), (self.ann_uid, add)
            )
            lines, closed = self.state()
            if isinstance(added, Exception):
                self.assertEqual(approved["approved"], 1)
                self.assertEqual((lines, closed), ([(2, "approved")], True))
            else:
                self.assertEqual(approved["approved"], 0)
                self.assertEqual((lines, closed), ([(2, "open"), (7, "open")], False))
            with self.transaction() as env:
                env[WEEK].reopen_week(self.today, self.ann_id)
                env[LINE].search(
                    [("employee_id", "=", self.ann_id), ("unit_amount", "=", 7)]
                ).unlink()

    def test_approve_and_change(self):
        """A07: hours are not approved with another number than the approver saw."""
        with self.transaction(self.ann_uid) as env:
            self.save(2)(env)
        with self.transaction(self.boss_uid) as env:
            team = env[WEEK].get_team(self.today)["people"]
            seen = next(row["seen"] for row in team if row["id"] == self.ann_id)

        def approve(env):
            return env[WEEK].approve_week(
                self.today, [{"id": self.ann_id, "seen": seen}]
            )

        def change(env):
            env[LINE].search([("employee_id", "=", self.ann_id)]).unit_amount = 9

        approved, changed = self.together(
            (self.boss_uid, approve), (self.ann_uid, change)
        )
        lines, _closed = self.state()
        self.assertEqual(
            lines,
            [(2, "approved")] if isinstance(changed, Exception) else [(9, "open")],
        )
        self.assertEqual(approved["approved"], int(isinstance(changed, Exception)))

    def test_start_twice(self):
        """T03: one timer, and the second screen shows it."""

        def start(env):
            return env[TIMER].start_timer(self.project_id)

        results = self.together((self.ann_uid, start), (self.ann_uid, start))
        self.assertEqual(sorted(r["changed"] for r in results), [False, True])
        self.assertEqual(results[0]["timer"]["id"], results[1]["timer"]["id"])

    def test_stop_twice(self):
        """T04: the hours once."""
        with self.transaction(self.ann_uid) as env:
            timer = env[TIMER].start_timer(self.project_id)["timer"]

        def stop(env):
            return env[TIMER].stop_timer(timer["id"])

        results = self.together((self.ann_uid, stop), (self.ann_uid, stop))
        self.assertEqual(sorted(r["changed"] for r in results), [False, True])
        lines, _closed = self.state()
        self.assertEqual(len(lines), 1)

    def test_stop_and_type(self):
        """A timer that adds to an entry does not overwrite what is typed there at the same moment."""
        with self.transaction(self.ann_uid) as env:
            env[LINE].create(
                {
                    "employee_id": self.ann_id,
                    "project_id": self.project_id,
                    "date": self.today,
                    "unit_amount": 1,
                }
            )
            timer = env[TIMER].start_timer(self.project_id)["timer"]

        def stop(env):
            return env[TIMER].stop_timer(timer["id"], 2)

        def add(env):
            line = env[LINE].search([("employee_id", "=", self.ann_id)], limit=1)
            line.unit_amount += 3

        self.together((self.ann_uid, stop), (self.ann_uid, add))
        lines, _closed = self.state()
        self.assertEqual(lines, [(6, "open")])

    def test_two_jobs(self):
        """R05: one mail for each."""
        with self.transaction() as env:
            company = env["res.company"].browse(self.company_id)
            company.pan_remind_employee = True
            # Of a period before the running one, as after some weeks.
            company.pan_remind_employee_until = False

        def remind(env):
            model = env["pan.timesheet.reminder"]
            company = env["res.company"].browse(self.company_id)
            model._remind_company(company, "employee")
            return True

        self.together((SUPERUSER_ID, remind), (SUPERUSER_ID, remind))
        with self.transaction() as env:
            mails = env["mail.mail"].search(
                [("email_to", "like", f"ann@{self.name.replace(' ', '')}")]
            )
            self.assertEqual(len(mails), 1)


class _Transaction:
    """An environment on a real cursor: committed at the end, rolled back on an error."""

    def __init__(self, registry, dbname, uid, company_id):
        self.registry, self.dbname, self.uid, self.company_id = (
            registry,
            dbname,
            uid,
            company_id,
        )

    def __enter__(self):
        self.cr = db_connect(self.dbname).cursor()
        self.cr.transaction = None
        context = {"allowed_company_ids": [self.company_id]} if self.company_id else {}
        return api.Environment(self.cr, self.uid, context)

    def __exit__(self, error_type, error, traceback):
        try:
            if error_type is None:
                self.cr.commit()
            else:
                self.cr.rollback()
        finally:
            self.cr.close()

# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import json

from odoo import fields
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import mute_logger

WEEK = "pan.timesheet.week"
TIMER = "pan.timesheet.timer"
LINE = "account.analytic.line"
USER = "hr_timesheet.group_hr_timesheet_user"


@tagged("post_install", "-at_install")
class TestRpc(HttpCase):
    """What somebody gets done who leaves the screen alone and calls the server."""

    def setUp(self):
        super().setUp()
        self.users = {
            "ann": new_test_user(self.env, "rpc_ann", groups=USER),
            "bob": new_test_user(self.env, "rpc_bob", groups=USER),
            "boss": new_test_user(
                self.env, "rpc_boss", groups="hr_timesheet.group_hr_timesheet_approver"
            ),
            "portal": new_test_user(self.env, "rpc_portal", groups="base.group_portal"),
        }
        self.people = {
            name: self.env["hr.employee"].create(
                {"name": name, "user_id": self.users[name].id}
            )
            for name in ("ann", "bob", "boss")
        }
        self.people["ann"].parent_id = self.people["boss"]
        self.project = self.env["project.project"].create(
            {"name": "RPC", "privacy_visibility": "employees"}
        )
        self.today = str(fields.Date.today())
        self.line = self.env[LINE].create(
            {
                "employee_id": self.people["ann"].id,
                "project_id": self.project.id,
                "date": self.today,
                "unit_amount": 2,
            }
        )
        self.env.flush_all()

    def call(self, login, model, method, *args, **kwargs):
        """The result, or the name of the error."""
        self.authenticate(f"rpc_{login}", f"rpc_{login}")
        params = {"model": model, "method": method, "args": args, "kwargs": kwargs}
        with mute_logger(
            "odoo.http",
            "odoo.addons.base.models.ir_model",
            "odoo.addons.base.models.ir_rule",
        ):
            response = self.url_open(
                f"/web/dataset/call_kw/{model}/{method}",
                data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": params}),
                headers={"Content-Type": "application/json"},
            ).json()
        return (
            response["error"]["data"]["name"].rsplit(".")[-1]
            if "error" in response
            else response["result"]
        )

    def approve(self):
        ann = self.people["ann"].id
        team = self.call("boss", WEEK, "get_team", self.today)
        seen = next(row["seen"] for row in team["people"] if row["id"] == ann)
        return self.call(
            "boss", WEEK, "approve_week", self.today, [{"id": ann, "seen": seen}]
        )

    def test_locked(self):
        """L01, L02, L05: the ways around the screen."""
        self.assertEqual(self.approve(), {"approved": 1, "changed": []})
        ids = [self.line.id]
        hours = {"unit_amount": 9}
        own = {"context": {"pan_timesheets_own": True, "su": True}}
        new = {
            "project_id": self.project.id,
            "employee_id": self.people["ann"].id,
            "date": self.today,
            "unit_amount": 1,
        }
        for login in ("ann", "boss"):
            for error, method, args, kwargs in (
                ("UserError", "write", [ids, hours], {}),
                ("UserError", "write", [ids, hours], own),
                ("UserError", "web_save", [ids, hours], {"specification": {}}),
                ("UserError", "unlink", [ids], {}),
                ("UserError", "create", [[new]], {}),
                ("AccessError", "write", [ids, {"pan_approval_state": "open"}], own),
            ):
                with self.subTest(login=login, method=method, kwargs=kwargs):
                    self.assertEqual(
                        self.call(login, LINE, method, *args, **kwargs), error
                    )
        self.env.invalidate_all()
        self.assertEqual(self.line.unit_amount, 2)

    def test_who(self):
        """X02, A03, A10, W15"""
        ann = self.people["ann"].id
        for login, method, args in (
            ("bob", "get_week", [ann, self.today]),
            ("bob", "get_team", [self.today]),
            ("bob", "get_week", [ann, self.today, "month"]),
            ("bob", "get_team_grid", [self.today]),
            ("portal", "get_team_grid", []),
            ("bob", "reopen_week", [self.today, ann]),
            ("ann", "approve_week", [self.today, [{"id": ann, "seen": ""}]]),
            ("portal", "get_week", []),
            ("portal", "get_team", []),
        ):
            with self.subTest(login=login, method=method):
                self.assertEqual(self.call(login, WEEK, method, *args), "AccessError")
        for method in ("get_timer", "start_timer", "get_default_project"):
            self.assertEqual(self.call("portal", TIMER, method), "AccessError")

    def test_timer_source(self):
        """K16: a timer runs on what a module names, not on any record of any model."""
        for source in (
            {"model": "res.users", "id": self.users["boss"].id},
            {"model": "project.task", "id": 1},
            {"model": ["x"], "id": 1},
            {"id": 1},
            "project.task,1",
        ):
            answer = self.call("ann", TIMER, "start_timer", source=source)
            with self.subTest(source=source):
                self.assertEqual(answer, "UserError")
        self.assertFalse(self.call("ann", TIMER, "get_timer"))

    def test_private(self):
        """What starts with an underscore cannot be called, and the timer has no other door."""
        self.approve()
        for model, method in (
            (LINE, "_pan_reopen"),
            (LINE, "_pan_approve"),
            ("pan.timesheet.approval", "_open"),
            (TIMER, "_book"),
        ):
            with self.subTest(method=method):
                self.assertEqual(
                    self.call("boss", model, method, [self.line.id]), "AccessError"
                )
        for model in (TIMER, "pan.timesheet.lock", "pan.timesheet.reminder"):
            with self.subTest(model=model):
                self.assertEqual(
                    self.call("boss", model, "search_read", []), "AccessError"
                )
        self.assertEqual(
            self.call(
                "boss",
                "pan.timesheet.approval",
                "create",
                [
                    {
                        "employee_id": self.people["bob"].id,
                        "date_from": self.today,
                        "date_to": self.today,
                    }
                ],
            ),
            "AccessError",
        )

    def test_timer(self):
        """T01 over HTTP"""
        timer = self.call("ann", TIMER, "start_timer", self.project.id)["timer"]
        self.assertTrue(self.call("bob", TIMER, "stop_timer", timer["id"])["changed"])
        result = self.call("ann", TIMER, "stop_timer", timer["id"])
        self.assertEqual(set(result.values()), {False})

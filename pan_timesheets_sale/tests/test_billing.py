# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import json
from datetime import date

from freezegun import freeze_time
from psycopg2 import IntegrityError

from odoo.addons.pan_timesheets.tests.common import (
    ADMINISTRATOR,
    FRI,
    MON,
    TUE,
    TimesheetCase,
)
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, HttpCase, new_test_user, tagged
from odoo.tools import mute_logger

WEEK = "pan.timesheet.week"


class BillingCase(TimesheetCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        product = cls.env["product.product"].create(
            {
                "name": "Advice",
                "type": "service",
                "service_policy": "delivered_timesheet",
                "service_tracking": "no",
            }
        )
        customer = cls.env["res.partner"].create({"name": "Customer"})
        order = cls.env["sale.order"].create(
            {
                "partner_id": customer.id,
                "company_id": cls.company.id,
                "order_line": [(0, 0, {"product_id": product.id})],
            }
        )
        order.action_confirm()
        cls.item = order.order_line
        cls.project.write({"allow_billable": True, "partner_id": customer.id})
        cls.design.sale_line_id = cls.item
        cls.build.sale_line_id = False
        cls.company.pan_billing_rate = True

    def billing(self, person, day=MON, viewer=None):
        return self.week(viewer or person).get_week(person.id, str(day)).get("billing")

    def board(self, person, day=MON):
        return self.week(person).get_leaderboard(str(day))

    @staticmethod
    def names(people):
        return [person["name"] for person in people]


@tagged("post_install", "-at_install")
class TestBilling(BillingCase):
    def test_off(self):
        """B01: off by default, and then nothing about it leaves the server."""
        new = self.env["res.company"].create({"name": "New"})
        self.assertFalse(new.pan_billing_rate or new.pan_billing_leaderboard)
        self.company.pan_billing_rate = False
        self.assertIsNone(self.billing(self.ann))

    def test_month(self):
        """B02, B03: billable against the target, all hours, and which of them are approved."""
        self.ann.pan_billable_target = 20
        self.write_hours(self.ann, MON, 6)
        self.write_hours(self.ann, date(2030, 1, 1), 5)
        self.write_hours(self.ann, date(2030, 1, 31), 1)
        self.write_hours(self.ann, date(2029, 12, 31), 7)
        self.write_hours(self.ann, date(2030, 2, 1), 7)
        self.write_hours(self.ann, TUE, 2, self.build)
        self.write_hours(self.bob, MON, 8)
        self.approve(self.boss, self.ann)
        self.assertEqual(
            self.billing(self.ann),
            {
                "month": "2030-01-01",
                "billable": 12,
                "billable_approved": 6,
                "total": 14,
                "total_approved": 8,
                "target": 20,
                "percent": 60,
            },
        )

    def test_percent(self):
        """B03: 100 is reached, and not almost."""
        percent = self.env[WEEK]._pan_get_percent
        self.assertEqual(percent(119.9, 120), 99)
        self.assertEqual(percent(120, 120), 100)
        self.assertEqual(percent(0.1 + 0.2, 0.3), 100)
        self.assertEqual(percent(150, 120), 125)
        self.assertEqual((percent(5, 0), percent(-5, 10)), (0, 0))

    def test_kinds(self):
        """B04: all kinds of invoicing count, as in Community; time off does not."""
        for policy in (
            "delivered_timesheet",
            "ordered_prepaid",
            "delivered_manual",
            "delivered_milestones",
        ):
            with self.subTest(policy=policy):
                self.item.product_id.product_tmpl_id.service_policy = policy
                line = self.write_hours(self.ann, MON, 3)
                self.assertNotIn(line.timesheet_invoice_type, (False, "non_billable"))
                self.assertEqual(self.billing(self.ann)["billable"], 3)
                line.unlink()
        line = self.write_hours(self.ann, MON, 3)
        self.env.cr.execute(
            "UPDATE account_analytic_line SET pan_approval_state = 'time_off' WHERE id = %s",
            [line.id],
        )
        self.env.invalidate_all()
        billing = self.billing(self.ann)
        self.assertEqual((billing["billable"], billing["total"]), (0, 3))

    def test_saved(self):
        """B02: a cell that is saved brings the new numbers along."""
        result = self.save(self.ann, self.ann, MON, 4)
        self.assertEqual(result["week"]["billing"]["billable"], 4)

    def test_which_month_by_day_and_month(self):
        """A month is that month, also when it starts at a weekend."""
        week = self.week(self.ann)
        for day, scale, month in (
            ("2030-06-01", "month", "2030-06-01"),
            ("2030-05-31", "day", "2030-05-01"),
            ("2030-06-01", "week", "2030-05-01"),
        ):
            found = week.get_week(self.ann.id, day, scale)
            self.assertEqual(found["scale"], scale)
            self.assertEqual(found["billing"]["month"], month)
        self.company.pan_billing_leaderboard = True
        board = week.get_leaderboard("2030-06-01", "month")
        self.assertEqual(board["month"], "2030-06-01")

    def test_which_month(self):
        """B05: a week over two months has the month of today, or that of most of its days."""
        months = {
            MON: "2030-01-01",
            date(2029, 12, 31): "2030-01-01",
            date(2030, 1, 28): "2030-01-01",
            date(2030, 2, 25): "2030-02-01",
        }
        for day, month in months.items():
            with self.subTest(day=day):
                self.assertEqual(self.billing(self.ann, day)["month"], month)
        # In that week it is 31 January in Amsterdam and 1 February in Auckland.
        with freeze_time("2030-01-31 20:00:00"):
            for zone, month in (
                ("Europe/Amsterdam", "2030-01-01"),
                ("Pacific/Auckland", "2030-02-01"),
            ):
                week = self.week(self.ann).with_context(tz=zone)
                found = week.get_week(self.ann.id, "2030-01-28")["billing"]["month"]
                self.assertEqual(found, month)

    def test_days(self):
        """B06: in days, by the company of the employee."""
        self.company.timesheet_encode_uom_id = self.env.ref("uom.product_uom_day")
        self.ann.pan_billable_target_shown = 15
        self.assertEqual(self.ann.pan_billable_target, 120)
        self.assertEqual(self.ann.pan_billable_target_unit, "days")
        self.write_hours(self.ann, MON, 6)
        billing = self.billing(self.ann)
        self.assertEqual((billing["billable"], billing["target"]), (0.75, 15))
        self.company.timesheet_encode_uom_id = self.env.ref("uom.product_uom_hour")
        self.assertEqual(self.ann.pan_billable_target_shown, 120)

    def test_target(self):
        """B07: set on the employee, by who manages employees; the others cannot read it."""
        officer = new_test_user(
            self.env,
            "billing_officer",
            groups="hr.group_hr_user",
            company_id=self.company.id,
            company_ids=[(6, 0, self.company.ids)],
        )
        with Form(self.ann.with_user(officer)) as form:
            form.pan_billable_target_shown = 100
        self.assertEqual(self.ann.pan_billable_target, 100)
        # A Timesheets Administrator manages employees too in Odoo.
        self.assertTrue(self.admin.user_id.has_group("hr.group_hr_user"))
        for person in (self.ann, self.boss):
            employee = self.ann.with_user(person.user_id)
            for name in ("pan_billable_target", "pan_billable_target_shown"):
                with self.subTest(person=person.name, name=name):
                    with self.assertRaises(AccessError):
                        employee.read([name])
                    # Odoo reads the public employee instead, that does not have it.
                    with self.assertRaises(ValueError):
                        employee.search([(name, ">", 1)])
            with self.assertRaises(AccessError):
                employee.pan_billable_target_shown = 1
        for wrong in (-1, 745):
            with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"):
                with self.env.cr.savepoint():
                    self.ann.pan_billable_target = wrong
                    self.env.flush_all()

    def test_target_list(self):
        """B08: everybody at once in one list, without who works in a company that does not use it."""
        other = self.env["res.company"].create({"name": "Other"})
        self.env["hr.employee"].create({"name": "Far", "company_id": other.id})
        action = self.env.ref("pan_timesheets_sale.action_billable_targets")
        people = self.env["hr.employee"].search(
            [
                ("company_id.pan_billing_rate", "=", True),
                ("id", "in", (self.ann | self.bob).ids),
            ]
        )
        self.assertIn("pan_billing_rate", action.domain)
        self.assertEqual(people, self.ann | self.bob)
        people.write({"pan_billable_target_shown": 90})
        self.assertEqual(people.mapped("pan_billable_target"), [90, 90])

    def test_past(self):
        """B09: there is one target, also for the months before."""
        self.ann.pan_billable_target = 10
        self.write_hours(self.ann, date(2029, 12, 12), 5)
        self.assertEqual(self.billing(self.ann, date(2029, 12, 12))["percent"], 50)
        self.ann.pan_billable_target = 5
        self.assertEqual(self.billing(self.ann, date(2029, 12, 12))["percent"], 100)

    def test_only_own(self):
        """B10: an approver sees the week of somebody, and not their target."""
        self.assertIsNone(self.billing(self.ann, viewer=self.boss))
        with self.assertRaises(AccessError):
            self.billing(self.ann, viewer=self.bob)

    def test_settings(self):
        """B11: turning the indicators off takes the leaderboard along."""
        with Form(self.env["res.config.settings"]) as form:
            form.pan_billing_leaderboard = True
        form.save().execute()
        self.assertTrue(self.company._pan_has_leaderboard())
        with Form(self.env["res.config.settings"]) as form:
            form.pan_billing_rate = False
        form.save().execute()
        self.assertFalse(self.company.pan_billing_leaderboard)
        self.company.pan_billing_leaderboard = True
        self.company.pan_billing_rate = False
        self.company.pan_billing_rate = True
        self.assertFalse(self.company._pan_has_leaderboard())


@tagged("post_install", "-at_install")
class TestLeaderboard(BillingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.pan_billing_leaderboard = True
        cls.ann.pan_billable_target = 20
        cls.bob.pan_billable_target = 10
        cls.eve.pan_billable_target = 100
        cls.write_hours(cls.ann, MON, 8)
        cls.write_hours(cls.bob, MON, 6)
        cls.write_hours(cls.bob, TUE, 1, cls.build)
        cls.write_hours(cls.eve, MON, 9)
        cls.write_hours(cls.boss, MON, 5)

    def test_rank(self):
        """B12: by the target, or by all hours. Without a target nobody is on the first."""
        board = self.board(self.ann)
        self.assertEqual(self.names(board["rate"]), ["Bob", "Ann", "Eve"])
        self.assertEqual(self.names(board["total"]), ["Eve", "Ann", "Bob", "Boss"])
        self.assertEqual(self.billing(self.ann)["top"], board["rate"])
        self.assertEqual(board["month"], "2030-01-01")

    def test_what_leaves(self):
        """B13: of somebody else only the name, the picture and the hours."""
        board = self.board(self.ann)
        for person in [*board["rate"], *board["total"], *self.billing(self.ann)["top"]]:
            if person["name"] == "Ann":
                self.assertTrue(person["is_own"])
            else:
                self.assertEqual(set(person), {"id", "name", "value"})
        self.assertEqual(board["rate"][1]["percent"], 40)
        self.assertNotIn("percent", board["total"][1])

    def test_off(self):
        """B12: with the setting off nothing about others is sent, whatever is asked."""
        for values in (
            {"pan_billing_leaderboard": False},
            {"pan_billing_rate": False, "pan_billing_leaderboard": True},
        ):
            self.company.write({"pan_billing_rate": True, **values})
            with self.subTest(values=values):
                with self.assertRaises(UserError):
                    self.board(self.ann)
                sent = json.dumps(self.week(self.ann).get_week(False, str(MON)))
                self.assertNotIn("Bob", sent)
                self.assertNotIn("top", (self.billing(self.ann) or {}))

    def test_companies(self):
        """B14: a company is not in the leaderboard of another, also not over both at once."""
        other = self.env["res.company"].create({"name": "Other"})
        user = self.ann.user_id
        user.company_ids |= other
        far = self.env["hr.employee"].create(
            {"name": "Far", "company_id": other.id, "pan_billable_target": 1}
        )
        both = [self.company.id, other.id]
        self.Line.with_context(allowed_company_ids=both).create(
            {
                "employee_id": far.id,
                "project_id": self.make_project("Far", company_id=other.id).id,
                "date": MON,
                "unit_amount": 9,
            }
        )
        week = self.week(self.ann).with_context(allowed_company_ids=both)
        board = week.get_leaderboard(str(MON))
        self.assertNotIn("Far", self.names(board["total"]))
        # Somebody who lost the company does not see its people any more.
        user.write({"company_id": other.id, "company_ids": [(6, 0, other.ids)]})
        with self.assertRaises(UserError):
            self.board(self.ann)

    def test_archived(self):
        """B15: who left is not there, and somebody without a user is."""
        self.bob.active = False
        self.eve.user_id = False
        self.assertEqual(self.names(self.board(self.ann)["rate"]), ["Ann", "Eve"])

    def test_same(self):
        """B16: the same rate is in the order of the names, every time."""
        self.bob.pan_billable_target = 15
        self.write_hours(self.eve, FRI, 31)
        self.assertEqual(
            self.names(self.board(self.ann)["rate"]), ["Ann", "Bob", "Eve"]
        )

    def test_tip(self):
        """B17: another one every day, in the language of the reader, and none when the list is empty."""
        Tip = self.env["pan.timesheet.tip"]
        tips = Tip.search([])
        self.assertGreater(len(tips), 5)
        first = self.board(self.ann)["tip"]
        self.assertEqual(self.board(self.bob)["tip"], first)
        with freeze_time("2030-01-12 09:00:00"):
            self.assertNotEqual(self.board(self.ann)["tip"], first)
        tips[1:].active = False
        self.env["res.lang"]._activate_lang("nl_NL")
        tips[0].with_context(lang="nl_NL").text = "Een tip"
        dutch = self.week(self.ann).with_context(lang="nl_NL")
        self.assertEqual(dutch.get_leaderboard(str(MON))["tip"], "Een tip")
        tips.unlink()
        self.assertEqual(self.board(self.ann)["tip"], "")
        with self.assertRaises(AccessError):
            Tip.with_user(self.admin.user_id).create({"text": "Mine"})

    def test_many(self):
        """B18: more people, no more queries."""

        def count():
            self.env.flush_all()
            self.env.invalidate_all()
            before = self.env.cr.sql_log_count
            self.board(self.ann)
            self.billing(self.ann)
            return self.env.cr.sql_log_count - before

        count()
        few = count()
        people = self.env["hr.employee"].create(
            [
                {
                    "name": f"P{number}",
                    "company_id": self.company.id,
                    "pan_billable_target": 10,
                }
                for number in range(40)
            ]
        )
        self.env["account.analytic.line"].create(
            [
                {
                    "employee_id": person.id,
                    "project_id": self.project.id,
                    "task_id": self.design.id,
                    "date": MON,
                    "unit_amount": 1,
                }
                for person in people
            ]
        )
        self.assertLessEqual(count(), few)


@tagged("post_install", "-at_install")
class TestBillingRpc(HttpCase):
    def test_portal(self):
        """B19: a customer in the portal gets nothing, and what has an underscore cannot be called."""
        self.env.company.write(
            {"pan_billing_rate": True, "pan_billing_leaderboard": True}
        )
        new_test_user(self.env, "bill_portal", groups="base.group_portal")
        new_test_user(self.env, "bill_admin", groups=ADMINISTRATOR)
        for login, method, error in (
            ("bill_portal", "get_leaderboard", "AccessError"),
            ("bill_admin", "get_leaderboard", "UserError"),
            ("bill_admin", "_pan_add_up_month", "AccessError"),
        ):
            self.authenticate(login, login)
            params = {"model": WEEK, "method": method, "args": [], "kwargs": {}}
            with self.subTest(method=method), mute_logger("odoo.http"):
                answer = self.url_open(
                    f"/web/dataset/call_kw/{WEEK}/{method}",
                    data=json.dumps(
                        {"jsonrpc": "2.0", "method": "call", "params": params}
                    ),
                    headers={"Content-Type": "application/json"},
                ).json()
                self.assertIn(error, answer["error"]["data"]["name"])

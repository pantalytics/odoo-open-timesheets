# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError, ValidationError

from .common import APPROVER, FRI, MON, SAT, THU, TUE, USER, WED, TimesheetCase


class TestApproval(TimesheetCase):
    def test_approve_and_reopen(self):
        """A01, A02, A09: the list, approve, the employee sees it, reopen, the history."""
        line = self.write_hours(self.ann, MON, 8)
        row = self.team_row(self.boss, self.ann)
        self.assertEqual((row["value"], row["open"], row["expected"]), (8, 8, 40))
        self.assertEqual(row["state"], "open")
        self.assertEqual(
            self.approve(self.boss, self.ann), {"approved": 1, "changed": []}
        )
        self.assertEqual(line.pan_approval_state, "approved")
        self.assertEqual(line.pan_approved_by_id, self.boss.user_id)
        self.assertTrue(line.pan_approved_on)
        week = self.week(self.ann).get_week()
        self.assertEqual(week["state"], "approved")
        self.assertEqual(week["approvals"][0]["name"], "Boss")
        self.assertEqual(self.team_row(self.boss, self.ann)["state"], "approved")

        self.week(self.boss).reopen_week(str(MON), self.ann.id)
        self.assertEqual(line.pan_approval_state, "open")
        self.assertFalse(line.pan_approved_by_id)
        self.assertEqual(self.week(self.ann).get_week()["state"], "open")
        history = self.env["pan.timesheet.approval"].search(
            [("employee_id", "=", self.ann.id)]
        )
        self.assertEqual(len(history), 1)
        self.assertEqual(history.approved_by_id, self.boss.user_id)
        self.assertEqual(history.reopened_by_id, self.boss.user_id)

    def test_approve_a_partly_approved_week(self):
        """A21: a week with only approved hours that nobody closed is approved after all, and not Missing then."""
        line = self.write_hours(self.ann, MON, 8)
        line.with_user(self.boss.user_id)._pan_approve()
        row = self.team_row(self.boss, self.ann)
        self.assertEqual(
            (row["state"], row["waiting"], row["open"]), ("partly", True, 0)
        )
        self.assertEqual(self.approve(self.boss, self.ann)["approved"], 1)
        row = self.team_row(self.boss, self.ann)
        self.assertEqual(
            (row["state"], row["waiting"], row["missing"]), ("approved", False, False)
        )
        self.assertEqual(self.approve(self.boss, self.ann)["approved"], 0)

    def test_not_yours(self):
        """A03, A04, A10: not somebody else's, not your own."""
        self.write_hours(self.ann, MON, 8)
        self.write_hours(self.boss, MON, 8)
        self.assertIsNone(self.team_row(self.eve, self.ann))
        self.assertIsNone(self.team_row(self.boss, self.boss))
        people = [{"id": self.ann.id, "seen": "x"}]
        for user in (self.eve, self.bob, self.ann):
            with self.subTest(user=user.name), self.assertRaises(AccessError):
                self.week(user).approve_week(str(MON), people)
        with self.assertRaises(AccessError):
            self.week(self.boss).approve_week(
                str(MON), [{"id": self.boss.id, "seen": "x"}]
            )
        with self.assertRaises(AccessError):
            self.week(self.bob).get_team(str(MON))
        self.approve(self.boss, self.ann)
        for user in (self.eve, self.bob, self.ann):
            with self.subTest(user=user.name), self.assertRaises(AccessError):
                self.week(user).reopen_week(str(MON), self.ann.id)

    def test_administrator(self):
        """A04: an Administrator approves everybody, also themselves."""
        self.write_hours(self.ann, MON, 8)
        self.write_hours(self.admin, MON, 8)
        self.assertEqual(self.approve(self.admin, self.ann, self.admin)["approved"], 2)

    def test_approver_before_manager(self):
        """A05: the manager approves only when no approver is set."""
        self.write_hours(self.ann, MON, 8)
        self.ann.pan_timesheet_approver_id = self.eve.user_id
        self.assertIsNone(self.team_row(self.boss, self.ann))
        with self.assertRaises(AccessError):
            self.week(self.boss).approve_week(
                str(MON), [{"id": self.ann.id, "seen": "x"}]
            )
        self.assertEqual(self.approve(self.eve, self.ann)["approved"], 1)

    def test_manager_without_the_right(self):
        """A manager who has only the right to their own hours approves nobody."""
        self.ann.parent_id = self.bob
        self.write_hours(self.ann, MON, 8)
        with self.assertRaises(AccessError):
            self.week(self.bob).get_team(str(MON))
        self.assertFalse(self.ann._pan_get_approver())
        with self.assertRaises(ValidationError):
            self.ann.pan_timesheet_approver_id = self.bob.user_id

    def test_old_screen(self):
        """A06: hours that changed after the approver looked are not approved, the others are."""
        line = self.write_hours(self.ann, MON, 8)
        self.write_hours(self.bob, MON, 8)
        rows = [self.team_row(self.boss, person) for person in (self.ann, self.bob)]
        line.with_user(self.ann.user_id).unit_amount = 9
        result = self.week(self.boss).approve_week(
            str(MON), [{"id": row["id"], "seen": row["seen"]} for row in rows]
        )
        self.assertEqual(result, {"approved": 1, "changed": ["Ann"]})
        self.assertEqual(line.pan_approval_state, "open")

    def test_until_today(self):
        """A11: hours after today are not approved, and the days after today stay open."""
        self.write_hours(self.ann, MON, 8)
        saturday = self.write_hours(self.ann, SAT, 2)
        self.approve(self.boss, self.ann)
        self.assertEqual(saturday.pan_approval_state, "open")
        self.write_hours(self.ann, "2030-01-13", 1)
        self.assertEqual(self.team_row(self.boss, self.ann)["state"], "partly")
        with self.assertRaises(UserError):
            self.write_hours(self.ann, FRI, 1)

    def test_nothing_to_approve(self):
        """A12"""
        self.assertEqual(self.approve(self.boss, self.ann)["approved"], 0)
        self.write_hours(self.ann, MON, 8)

    def test_selection(self):
        """A08: some entries from the list. The week stays open, and what was shown is what is approved."""
        one = self.write_hours(self.ann, MON, 8)
        self.write_hours(self.ann, TUE, 8)
        action = one.with_user(self.boss.user_id).action_pan_approve()
        wizard = (
            self.env[action["res_model"]]
            .with_user(self.boss.user_id)
            .browse(action["res_id"])
        )
        self.assertEqual(wizard.hours, 8)
        one.with_user(self.ann.user_id).unit_amount = 9
        with self.assertRaises(UserError):
            wizard.action_approve()
        action = one.with_user(self.boss.user_id).action_pan_approve()
        wizard.browse(action["res_id"]).action_approve()
        self.assertEqual(one.pan_approval_state, "approved")
        self.assertEqual(self.team_row(self.boss, self.ann)["state"], "partly")
        self.write_hours(self.ann, MON, 1, task=self.build)
        with self.assertRaises(AccessError):
            one.with_user(self.eve.user_id).action_pan_reopen()
        with self.assertRaises(AccessError):
            one.with_user(self.ann.user_id).action_pan_reopen()
        one.with_user(self.boss.user_id).action_pan_reopen()
        self.assertEqual(one.pan_approval_state, "open")

    def test_selection_of_others(self):
        line = self.write_hours(self.ann, MON, 8)
        for user in (self.eve, self.ann):
            with self.subTest(user=user.name), self.assertRaises(AccessError):
                line.with_user(user.user_id).action_pan_approve()

    def test_reopen_one_entry(self):
        """Opening one entry of an approved week opens its day, the other days stay approved."""
        monday = self.write_hours(self.ann, MON, 8)
        tuesday = self.write_hours(self.ann, TUE, 8)
        self.approve(self.boss, self.ann)
        tuesday.with_user(self.boss.user_id).action_pan_reopen()
        tuesday.with_user(self.ann.user_id).unit_amount = 7
        self.write_hours(self.ann, TUE, 1, task=self.build)
        self.assertEqual(monday.pan_approval_state, "approved")
        for day in (MON, "2030-01-09"):
            with self.subTest(day=day), self.assertRaises(UserError):
                self.write_hours(self.ann, day, 1)
        periods = self.env["pan.timesheet.approval"].search(
            [("employee_id", "=", self.ann.id), ("reopened_on", "=", False)]
        )
        self.assertEqual(
            sorted((str(p.date_from), str(p.date_to)) for p in periods),
            [("2030-01-07", "2030-01-07"), ("2030-01-09", "2030-01-11")],
        )
        self.assertEqual(periods.approved_by_id, self.boss.user_id)

    def test_other_company(self):
        """A13: an Administrator approves in their own companies, and those that are on."""
        other = self.env["res.company"].create({"name": "Other Company"})
        calendar = self.env["resource.calendar"].create(
            {"name": "Other", "company_id": other.id}
        )
        carl = self.make_person(
            "Carl", USER, company_id=other.id, resource_calendar_id=calendar.id
        )
        self.assertIsNone(self.team_row(self.admin, carl))
        with self.assertRaises(AccessError):
            self.week(self.admin).approve_week(str(MON), [{"id": carl.id, "seen": "x"}])
        self.admin.user_id.company_ids |= other
        self.assertIsNone(self.team_row(self.admin, carl))

    def test_weeks_of_two_companies(self):
        """A15: a company whose week starts on Sunday is approved from Sunday, also next to one that starts on Monday."""
        other = self.env["res.company"].create(
            {"name": "Sunday", "pan_week_start": "7"}
        )
        self.boss.user_id.company_ids += other
        carl = self.make_person(
            "Carl",
            company_id=other.id,
            pan_timesheet_approver_id=self.boss.user_id.id,
            resource_calendar_id=self.calendar_of([], company_id=other.id).id,
        )
        project = self.make_project("Sunday", company_id=other.id)
        first = self.Line.with_context(allowed_company_ids=other.ids).create(
            {
                "employee_id": carl.id,
                "project_id": project.id,
                "date": "2030-01-06",
                "unit_amount": 2,
            }
        )
        self.write_hours(self.ann, MON, 8)
        Week = self.week(self.boss).with_context(
            allowed_company_ids=[self.company.id, other.id]
        )
        team = Week.get_team(str(MON))
        rows = {row["name"]: row for row in team["people"]}
        self.assertEqual((team["first"], rows["Ann"]["first"]), (str(MON), str(MON)))
        self.assertEqual(rows["Carl"]["first"], "2030-01-06")
        self.assertEqual(rows["Carl"]["value"], 2)
        people = [
            {"id": row["id"], "seen": row["seen"], "first": row["first"]}
            for row in (rows["Ann"], rows["Carl"])
        ]
        self.assertEqual(Week.approve_week(team["first"], people)["approved"], 2)
        self.assertEqual(first.pan_approval_state, "approved")
        closed = self.env["pan.timesheet.approval"].search(
            [("employee_id", "=", carl.id)]
        )
        self.assertEqual(str(closed.date_from), "2030-01-06")

    def test_left(self):
        """Somebody who left still has hours to approve."""
        self.write_hours(self.ann, MON, 8)
        self.ann.active = False
        self.assertEqual(self.approve(self.boss, self.ann)["approved"], 1)

    def test_public_profile(self):
        self.ann.pan_timesheet_approver_id = self.eve.user_id
        public = (
            self.env["hr.employee.public"]
            .with_user(self.bob.user_id)
            .browse(self.ann.id)
        )
        self.assertEqual(public.pan_timesheet_approver_id, self.eve.user_id)

    def test_report(self):
        """X01: approved and open apart."""
        self.write_hours(self.ann, MON, 8)
        self.write_hours(self.bob, MON, 5)
        self.approve(self.boss, self.ann)
        self.env.flush_all()
        rows = (
            self.env["timesheets.analysis.report"]
            .with_user(self.boss.user_id)
            ._read_group(
                [("project_id", "=", self.project.id)],
                ["pan_approval_state"],
                ["unit_amount:sum"],
            )
        )
        self.assertEqual(dict(rows), {"approved": 8, "open": 5})

    def test_speed(self):
        """X06: more people take no more queries."""
        self.write_hours(self.ann, MON, 8)
        self.week(self.boss).get_team(str(MON))
        self.env.invalidate_all()
        self.env.registry.clear_cache()
        start = self.env.cr.sql_log_count
        self.week(self.boss).get_team(str(MON))
        before = self.env.cr.sql_log_count - start
        people = self.env["hr.employee"].create(
            [
                {
                    "name": f"Person {n}",
                    "company_id": self.company.id,
                    "parent_id": self.boss.id,
                    "resource_calendar_id": self.calendar.id,
                }
                for n in range(20)
            ]
        )
        self.Line.create(
            [
                {
                    "employee_id": person.id,
                    "project_id": self.project.id,
                    "date": day,
                    "unit_amount": 8,
                }
                for person in people
                for day in (MON, TUE)
            ]
        )
        self.env.flush_all()
        self.env.invalidate_all()
        self.env.registry.clear_cache()
        start = self.env.cr.sql_log_count
        self.assertEqual(len(self.week(self.boss).get_team(str(MON))["people"]), 22)
        self.assertLess(self.env.cr.sql_log_count - start, before + 20)

    def test_approver_group(self):
        self.assertTrue(self.boss.user_id.has_group(APPROVER))

    def test_no_hours(self):
        """A18: entries of 0 hours, as Odoo makes for its own projects, are not waiting and close no week. They go
        along with real hours."""
        nothing = self.write_hours(self.ann, MON, 0)
        row = self.team_row(self.boss, self.ann)
        self.assertFalse(row["waiting"])
        self.assertFalse(self.week(self.ann).get_week(self.ann.id, str(MON))["waiting"])
        self.assertEqual(self.approve(self.boss, self.ann)["approved"], 0)
        self.assertEqual(nothing.pan_approval_state, "open")
        self.write_hours(self.ann, TUE, 1)  # the day is not closed
        self.assertTrue(self.team_row(self.boss, self.ann)["waiting"])
        self.assertEqual(self.approve(self.boss, self.ann)["approved"], 1)
        self.assertEqual(nothing.pan_approval_state, "approved")
        self.assertEqual(self.team_row(self.boss, self.ann)["state"], "approved")
        with self.assertRaises(UserError):
            self.write_hours(self.ann, MON, 1)

    def test_choose_approver(self):
        """A19: every internal user of the company can be found, and who misses the right is named."""
        field = self.env["hr.employee"]._fields["pan_timesheet_approver_id"]
        domain = field.get_comodel_domain(self.env["hr.employee"])
        portal = self.make_user("Portal", "base.group_portal")
        found = self.env["res.users"].search(domain)
        self.assertIn(self.bob.user_id, found)
        self.assertNotIn(portal, found)
        with self.assertRaises(ValidationError) as refused, self.env.cr.savepoint():
            self.ann.pan_timesheet_approver_id = self.bob.user_id
        self.assertIn("Bob needs the right", str(refused.exception))
        other = self.env["res.company"].create({"name": "Other"})
        olga = self.make_user("Olga", APPROVER, other)
        with self.assertRaises(ValidationError) as refused, self.env.cr.savepoint():
            self.ann.pan_timesheet_approver_id = olga
        self.assertIn("Olga has no access to Time Company", str(refused.exception))

    def test_missing(self):
        """A20: who wrote less than the contract up to today. Today is Friday."""
        for day in (MON, TUE, WED, THU):
            self.write_hours(self.ann, day, 8)
            self.write_hours(self.bob, day, 8)
        self.write_hours(self.bob, FRI, 8)
        missing = lambda who: self.team_row(self.admin, who)["missing"]  # noqa: E731
        self.assertTrue(missing(self.ann))
        self.assertFalse(missing(self.bob))
        with freeze_time("2030-01-10 09:00:00"):
            self.assertFalse(missing(self.ann))
        self.ann.resource_calendar_id = False
        self.assertFalse(missing(self.ann))
        self.approve(self.admin, self.eve)
        self.assertTrue(missing(self.eve))
        self.write_hours(self.eve, MON, 1)
        self.approve(self.admin, self.eve)
        self.assertFalse(missing(self.eve))  # approved is good as it is

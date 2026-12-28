# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime

from freezegun import freeze_time
from psycopg2.errors import CheckViolation

from odoo.tools import mute_logger

from .common import ADMINISTRATOR, MON, USER, TimesheetCase

MODEL = "pan.timesheet.reminder"


class TestReminder(TimesheetCase):
    def setUp(self):
        super().setUp()
        # The jobs commit per company; a test cannot.
        progress = self.env.registry["ir.cron"]
        self.patch(progress, "_commit_progress", lambda *args, **kwargs: float("inf"))
        self.env["res.company"].search([("id", "!=", self.company.id)]).write(
            {"pan_remind_employee": False, "pan_remind_approver": False}
        )

    def run_at(self, moment):
        """The mails of a run at this moment: {address: mail}."""
        before = self.env["mail.mail"].search([])
        with freeze_time(moment):
            self.env[MODEL]._cron_remind()
        mails = self.env["mail.mail"].search([]) - before
        self.assertEqual(len(mails), len(set(mails.mapped("email_to"))))
        return {mail.email_to: mail for mail in mails}

    def send(self, mails):
        """The addresses these mails really go to: one for each message."""
        sent = []
        server = type(self.env["ir.mail_server"])

        def send_email(server, message, *args, **kwargs):
            sent.append(message["To"])
            return message["Message-Id"]

        self.patch(server, "_disable_send", lambda server: False)
        self.patch(server, "send_email", send_email)
        self.patch(server, "_connect__", lambda *args, **kwargs: None)
        self.env["mail.mail"].union(*mails).send()
        return sent

    def fill(self, employee, days=5, hours=8):
        for day in range(days):
            self.write_hours(employee, MON.replace(day=MON.day + day), hours)

    def test_off(self):
        """R01"""
        self.assertFalse(self.company.pan_remind_employee)
        self.assertFalse(self.run_at("2030-01-14 08:00:00"))

    def test_employees(self):
        """R02, R03, R05, R07: who misses hours, once, not about the weeks before."""
        self.fill(self.ann, 3)
        self.fill(self.bob)
        self.company.pan_remind_employee = True
        # Monday 8:00 in Amsterdam
        self.assertEqual(
            self.company.pan_remind_employee_next, datetime(2030, 1, 14, 7)
        )
        self.assertFalse(self.run_at("2030-01-14 06:59:00"))
        mails = self.run_at("2030-01-14 07:00:00")
        self.assertIn("ann@example.com", mails)
        self.assertNotIn("bob@example.com", mails)
        body = mails["ann@example.com"].body_html
        self.assertIn("24:00", body)
        self.assertIn("40:00", body)
        self.assertIn("/odoo/my-week?day=2030-01-07", body)
        self.assertIn(self.company.name, body)
        self.assertEqual(mails["ann@example.com"].state, "outgoing")
        self.assertFalse(self.run_at("2030-01-14 07:30:00"))
        self.assertEqual(
            self.company.pan_remind_employee_next, datetime(2030, 1, 21, 7)
        )
        self.company.pan_remind_employee_next = "2030-01-14 07:00:00"
        self.assertFalse(self.run_at("2030-01-14 08:00:00"), "Remembered")

    def test_sent_once(self):
        """R11: one message for a reader, whose user has the same address as the employee."""
        self.fill(self.ann, 1)
        self.company.write({"pan_remind_employee": True, "pan_remind_approver": True})
        mails = self.run_at("2030-01-14 07:00:00")
        self.assertEqual(sum("ann@" in to for to in self.send(mails.values())), 1)
        mails = self.run_at("2030-01-16 07:00:00")
        sent = self.send(mails.values())
        self.assertEqual(len(sent), 1)
        self.assertIn("boss@example.com", sent[0])

    def test_link_names_the_company(self):
        """R12: who works for two companies lands in the one the mail is about."""
        self.company.write({"pan_remind_employee": True, "pan_remind_approver": True})
        self.fill(self.ann, 1)
        mail = self.run_at("2030-01-14 07:00:00")["ann@example.com"]
        self.assertIn(f"&amp;company={self.company.id}", mail.body_html)
        mail = self.run_at("2030-01-16 07:00:00")["boss@example.com"]
        self.assertIn(f"&amp;company={self.company.id}", mail.body_html)

    def test_no_approver(self):
        """R13: hours that no approver has are told to the Administrators of the company."""
        self.bob.parent_id = self.ann  # who may not approve
        self.fill(self.ann, 1)
        self.fill(self.bob, 2)
        self.ann.pan_timesheet_approver_id = self.eve.user_id
        self.eve.user_id.active = False
        other = self.env["res.company"].create({"name": "Other"})
        self.make_person("Olga", ADMINISTRATOR, company_id=other.id)
        self.company.pan_remind_approver = True
        mails = self.run_at("2030-01-16 07:00:00")
        self.assertIn("admin@example.com", mails)
        self.assertNotIn("olga@example.com", mails)
        self.assertNotIn("boss@example.com", mails)
        for text in ("Ann", "8:00", "Bob", "16:00"):
            self.assertIn(text, mails["admin@example.com"].body_html)
        people = {
            row["name"]: row["has_approver"]
            for row in self.week(self.admin).get_team(str(MON))["people"]
        }
        self.assertFalse(people["Ann"] or people["Bob"])
        self.bob.parent_id = self.boss
        self.assertTrue(self.team_row(self.admin, self.bob)["has_approver"])

    def test_week_start(self):
        """R14: the week of the company: from Sunday to Saturday when it says so."""
        self.company.pan_remind_employee = True
        self.company.pan_week_start = "7"
        self.assertEqual(
            self.company.pan_remind_employee_next, datetime(2030, 1, 13, 7)
        )
        mails = self.run_at("2030-01-13 07:00:00")
        self.assertIn("day=2030-01-06", mails["ann@example.com"].body_html)

    def test_default_recipients(self):
        """R15: one mail for each, also when the template says Default Recipients."""
        for kind in ("employee", "approver"):
            self.env.ref(f"pan_timesheets.mail_template_{kind}").use_default_to = True
        self.company.write({"pan_remind_employee": True, "pan_remind_approver": True})
        self.fill(self.ann, 1)
        for moment, address in (("14", "bob"), ("16", "boss")):
            mails = self.run_at(f"2030-01-{moment} 07:00:00")
            mail = mails[f"{address}@example.com"]
            self.assertEqual(len(self.send([mail])), 1)

    def test_other_week_start(self):
        """R16: a day between two weeks when they start on another day comes along with the week after it."""
        self.company.write({"pan_week_start": "6", "pan_remind_employee": True})
        self.env.flush_all()
        self.run_at("2030-01-12 07:00:00")  # Saturday 5 to Friday 11
        with freeze_time("2030-01-14 09:00:00"):
            self.company.pan_week_start = "7"  # 13 to 19: nobody asks about the 12th
            self.write_hours(self.ann, MON.replace(day=14), 40)
            self.ann.resource_calendar_id = self.calendar_of(
                [(day, 8, 16) for day in range(6)]
            )
        mail = self.run_at("2030-01-20 07:00:00")["ann@example.com"]
        self.assertIn("day=2030-01-13", mail.body_html)
        period = self.env[MODEL].search([("user_id", "=", self.ann.user_id.id)])[0]
        self.assertEqual(str(period.date_from), "2030-01-12")
        self.assertEqual(self.company.pan_remind_employee_until.day, 19)

    def test_approved_or_off(self):
        """R03: an approved week is done; who was off all week has nothing to fill in."""
        self.fill(self.ann, 1)
        self.approve(self.boss, self.ann)
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Off",
                "calendar_id": self.calendar.id,
                "resource_id": self.bob.resource_id.id,
                "company_id": self.company.id,
                "date_from": "2030-01-06 23:00:00",
                "date_to": "2030-01-13 22:59:59",
            }
        )
        self.company.pan_remind_employee = True
        mails = self.run_at("2030-01-14 07:00:00")
        self.assertNotIn("ann@example.com", mails)
        self.assertNotIn("bob@example.com", mails)
        self.assertIn("eve@example.com", mails)

    def test_language(self):
        """R02: the language of the reader."""
        self.env["res.lang"]._activate_lang("nl_NL")
        template = self.env.ref("pan_timesheets.mail_template_employee")
        template.with_context(lang="nl_NL").subject = "Uren {{ ctx.get('pan_first') }}"
        self.ann.user_id.lang = "nl_NL"
        self.company.pan_remind_employee = True
        mails = self.run_at("2030-01-14 07:00:00")
        self.assertEqual(mails["ann@example.com"].subject, "Uren 07-01-2030")
        self.assertIn("Your timesheet", mails["bob@example.com"].subject)

    def test_approvers(self):
        """R04: one mail for an approver, with everybody who waits."""
        self.fill(self.ann, 1)
        self.fill(self.bob, 2)
        self.eve.parent_id = self.boss
        self.company.pan_remind_approver = True
        mails = self.run_at("2030-01-16 07:00:00")
        self.assertEqual(list(mails), ["boss@example.com"])
        body = mails["boss@example.com"].body_html
        for text in ("Ann", "8:00", "Bob", "16:00", "/odoo/approve-timesheets?day="):
            self.assertIn(text, body)
        self.assertNotIn("Eve", body)

    def test_no_hours(self):
        """R17: entries of 0 hours are no reason for a mail to an approver."""
        self.company.pan_remind_approver = True
        self.write_hours(self.ann, MON, 0)
        self.assertFalse(self.run_at("2030-01-16 07:00:00"))

    def test_month(self):
        """R06: days after the end of the month, on the clock of the company."""
        self.company.write(
            {
                "pan_remind_employee": True,
                "pan_remind_employee_interval": "months",
                "pan_remind_employee_delay": 3,
            }
        )
        self.assertEqual(self.company.pan_remind_employee_next, datetime(2030, 2, 3, 7))
        self.assertFalse(self.run_at("2030-02-02 12:00:00"))
        mails = self.run_at("2030-02-03 07:00:00")
        self.assertIn("184:00", mails["ann@example.com"].body_html)
        self.assertEqual(self.company.pan_remind_employee_next, datetime(2030, 3, 3, 7))
        for delay in (0, 29):
            with (
                self.subTest(delay=delay),
                mute_logger("odoo.sql_db"),
                self.assertRaises(CheckViolation),
                self.env.cr.savepoint(),
            ):
                self.company.pan_remind_employee_delay = delay
                self.env.flush_all()

    def test_settings_do_not_move_it(self):
        """Saving Settings writes every value again; a run that is late is still due."""
        self.company.pan_remind_employee = True
        with freeze_time("2030-01-15 10:00:00"):
            self.company.write(
                {"pan_remind_employee": True, "pan_remind_employee_delay": 1}
            )
        self.assertEqual(
            self.company.pan_remind_employee_next, datetime(2030, 1, 14, 7)
        )

    def test_changed_while_waiting(self):
        """R18: a period that waits for its mail still gets one when the settings change, and none gets two."""
        week = {"pan_remind_employee": True}
        for name, before, changes, moments in (
            (
                "later",
                week,
                {"pan_remind_employee_delay": 2},
                {"14": None, "15": ("07", "13")},
            ),
            (
                "earlier",
                {**week, "pan_remind_employee_delay": 5},
                {"pan_remind_employee_delay": 1},
                {"14": ("07", "13"), "18": None, "21": ("14", "20")},
            ),
            (
                "other first day",
                week,
                {"pan_week_start": "7"},
                {"14": ("07", "12"), "20": ("13", "19")},
            ),
            (
                "months",
                week,
                {"pan_remind_employee_interval": "months"},
                {"14": None, "21": None, "32": ("07", "31")},
            ),
        ):
            with self.subTest(name=name), self.env.cr.savepoint() as savepoint:
                self.company.write(before)
                self.env.flush_all()
                with freeze_time("2030-01-14 06:00:00"):
                    self.company.write(changes)
                for day, period in moments.items():
                    moment = f"2030-01-{day}" if int(day) < 32 else "2030-02-01"
                    sent = self.run_at(f"{moment} 07:00:00")
                    self.assertEqual(bool(sent), bool(period), day)
                    self.assertFalse(self.run_at(f"{moment} 08:00:00"))
                    if period:
                        last = self.env[MODEL].search([])[0]
                        self.assertEqual(
                            (str(last.date_from)[-2:], str(last.date_to)[-2:]), period
                        )
                savepoint.rollback()
                self.env.invalidate_all()

    def test_changed_after_the_mail(self):
        """R18: the days that were mailed about are not in the next one."""
        self.company.pan_remind_employee = True
        self.run_at("2030-01-14 07:00:00")
        with freeze_time("2030-01-14 09:00:00"):
            self.company.pan_remind_employee_interval = "months"
        self.assertTrue(self.run_at("2030-02-01 07:00:00"))
        last = self.env[MODEL].search([])[0]
        self.assertEqual((last.date_from.day, last.date_to.day), (14, 31))
        with freeze_time("2030-02-01 09:00:00"):
            self.company.pan_remind_employee_interval = "weeks"
        self.assertTrue(self.run_at("2030-02-04 07:00:00"))
        last = self.env[MODEL].search([])[0]
        self.assertEqual((last.date_from.day, last.date_to.day), (1, 3))

    def get_last(self):
        last = self.env[MODEL].search([])[0]
        return str(last.date_from), str(last.date_to)

    def test_down(self):
        """R09: one mail about the days nobody was mailed about, a month at most."""
        self.company.pan_remind_employee = True
        for moment, period in (
            ("2030-01-29 12:00:00", ("2030-01-07", "2030-01-27")),
            ("2030-04-10 12:00:00", ("2030-03-08", "2030-04-07")),
        ):
            mails = self.run_at(moment)
            self.assertIn(
                "day=2030-01-21" if "01-29" in moment else "day=2030-04-01",
                mails["ann@example.com"].body_html,
            )
            self.assertEqual(self.get_last(), period)
            self.assertFalse(self.run_at(moment.replace("12:", "13:")))

    def test_changed_long_ago(self):
        """R19: with a longer wait since, no day falls out."""
        self.company.write(
            {"pan_remind_employee": True, "pan_remind_employee_delay": 28}
        )
        with freeze_time("2030-02-10 12:00:00"):
            self.company.pan_remind_employee_delay = 1
        self.assertTrue(self.run_at("2030-02-10 13:00:00"))
        self.assertEqual(self.get_last(), ("2030-01-07", "2030-02-03"))

    def test_off_and_on(self):
        """R20: turned off, changed and turned on again: no day gets a second mail, and none from before that one."""
        self.company.pan_remind_employee = True
        self.run_at("2030-01-14 07:00:00")
        with freeze_time("2030-01-15 09:00:00"):
            self.company.pan_remind_employee = False
            self.assertFalse(self.company.pan_remind_employee_next)
            self.company.pan_remind_employee_interval = "months"
            self.company.pan_remind_employee = True
        self.assertTrue(self.run_at("2030-02-01 07:00:00"))
        self.assertEqual(self.get_last(), ("2030-01-14", "2030-01-31"))
        self.company.pan_remind_employee = False
        with freeze_time("2030-03-13 09:00:00"):
            self.company.write(
                {"pan_remind_employee": True, "pan_remind_employee_interval": "weeks"}
            )
        self.assertFalse(self.run_at("2030-03-13 10:00:00"))
        self.assertTrue(self.run_at("2030-03-18 07:00:00"))
        self.assertEqual(self.get_last(), ("2030-03-11", "2030-03-17"))

    def test_companies(self):
        """R08, R10: another company has its own; one that fails does not stop the others."""
        other = self.env["res.company"].create({"name": "Other", "email": "o@e.com"})
        carl = self.make_person(
            "Carl", USER, company_id=other.id, resource_calendar_id=self.calendar.id
        )
        self.company.pan_remind_employee = True
        self.assertNotIn(
            carl.work_email, self.run_at("2030-01-14 07:00:00"), "It is off there"
        )
        other.pan_remind_employee = True
        original = type(self.env[MODEL])._remind_company

        def fails(model, company, kind):
            if company == self.company:
                raise ValueError("Broken")
            return original(model, company, kind)

        self.patch(type(self.env[MODEL]), "_remind_company", fails)
        with mute_logger("odoo.addons.pan_timesheets.models.reminder"):
            mails = self.run_at("2030-01-21 09:00:00")
        self.assertEqual(list(mails), ["carl@example.com"])

    def test_no_address(self):
        self.ann.work_email = False
        self.ann.user_id.email = False
        self.company.pan_remind_employee = True
        self.assertNotIn(False, self.run_at("2030-01-14 07:00:00"))

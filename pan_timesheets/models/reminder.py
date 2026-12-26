# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import logging
from collections import defaultdict
from datetime import timedelta

import pytz

from odoo import api, fields, models
from odoo.tools import format_date

from ..tools import days_between
from .res_company import KINDS

_logger = logging.getLogger(__name__)
USER = "hr_timesheet.group_hr_timesheet_user"


class TimesheetReminder(models.Model):
    """Who was reminded of which period. The key in the database is what makes a second mail impossible."""

    _name = "pan.timesheet.reminder"
    _description = "Timesheet Reminder"
    _order = "id desc"
    _rec_name = "user_id"

    kind = fields.Selection(
        [("employee", "Employee"), ("approver", "Approver")], required=True
    )
    company_id = fields.Many2one("res.company", required=True, ondelete="cascade")
    user_id = fields.Many2one("res.users", required=True, ondelete="cascade")
    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)

    _once = models.Constraint(
        "UNIQUE(company_id, kind, user_id, date_from, date_to)",
        "This reminder was sent already.",
    )

    @api.model
    def _cron_remind(self):
        """One company and kind per transaction. One that fails is tried again by the next run."""
        due = [
            (company, kind)
            for company in self.env["res.company"].search([])
            for kind in KINDS
            if company[f"pan_remind_{kind}"]
            and company[f"pan_remind_{kind}_next"]
            and company[f"pan_remind_{kind}_next"] <= fields.Datetime.now()
        ]
        for index, (company, kind) in enumerate(due, 1):
            try:
                with self.env.cr.savepoint():
                    self._remind_company(company, kind)
            except Exception:
                _logger.exception("No %s reminders for company %s", kind, company.id)
            if not self.env["ir.cron"]._commit_progress(1, remaining=len(due) - index):
                break

    @api.model
    def _remind_company(self, company, kind):
        first, last = self._get_last_period(company, kind)
        company = company.with_context(allowed_company_ids=company.ids).with_company(
            company
        )
        people = getattr(self.with_env(company.env), f"_get_{kind}s")(
            company, first, last
        )
        for user, values in people.items():
            if self._remember(company, kind, user, first, last):
                self._send(company, kind, user, first, last, values)
        company[f"pan_remind_{kind}_until"] = last
        following = company._pan_period(kind, last + timedelta(days=1))
        company[f"pan_remind_{kind}_next"] = company._pan_reminder_moment(
            kind, following
        )

    @api.model
    def _get_last_period(self, company, kind):
        """The last period whose moment is there: of a run that was missed for weeks only that one is news."""
        now = fields.Datetime.now()
        today = pytz.utc.localize(now).astimezone(company._pan_zone()).date()
        period = company._pan_period(kind, today)
        while company._pan_reminder_moment(kind, period) > now:
            period = company._pan_period(kind, period[0] - timedelta(days=1))
        # Weeks that start on another day since leave some days between two periods: those come along.
        first, last = period
        until = company[f"pan_remind_{kind}_until"]
        if until and timedelta(1) < first - until <= timedelta(7):
            first = until + timedelta(days=1)
        return first, last

    @api.model
    def _remember(self, company, kind, user, first, last):
        self.env.cr.execute(
            """
            INSERT INTO pan_timesheet_reminder
                   (company_id, kind, user_id, date_from, date_to, create_uid, create_date, write_uid, write_date)
            VALUES (%(company)s, %(kind)s, %(user)s, %(first)s, %(last)s, %(uid)s, %(now)s, %(uid)s, %(now)s)
            ON CONFLICT DO NOTHING
            """,
            {
                "company": company.id,
                "kind": kind,
                "user": user.id,
                "first": first,
                "last": last,
                "uid": self.env.uid,
                "now": fields.Datetime.now(),
            },
            log_exceptions=False,  # the other of two jobs has it: this one starts again
        )
        return bool(self.env.cr.rowcount)

    @api.model
    def _get_employees(self, company, first, last):
        """Who wrote less than the contract, on the days that are not approved yet."""
        employees = self.env["hr.employee"].search(
            [("company_id", "=", company.id), ("user_id.active", "=", True)]
        )
        employees = employees.filtered(lambda e: e.user_id.has_group(USER))
        expected = employees._pan_expected_hours(first, last)
        closed = self.env["pan.timesheet.approval"]._get_closed_days(
            employees, first, last
        )
        written = defaultdict(float)
        for employee, day, state, hours in self.env[
            "account.analytic.line"
        ]._read_group(
            [
                ("employee_id", "in", employees.ids),
                ("project_id", "!=", False),
                ("date", ">=", first),
                ("date", "<=", last),
            ],
            ["employee_id", "date:day", "pan_approval_state"],
            ["unit_amount:sum"],
        ):
            # The contract hours are without time off already, so its entries say nothing.
            if state != "time_off" and day not in closed[employee.id]:
                written[employee.id] += hours
        people = {}
        for employee in employees:
            asked = sum(
                (expected[employee.id] or {}).get(day, 0)
                for day in days_between(first, last)
                if day not in closed[employee.id]
            )
            if asked - written[employee.id] > 0.01:
                people[employee.user_id] = {
                    "employee": employee,
                    "written": written[employee.id],
                    "asked": asked,
                }
        return people

    @api.model
    def _get_approvers(self, company, first, last):
        """Who has hours waiting, with the employees they are of. Hours that nobody else can approve are for the
        Administrators."""
        people = defaultdict(list)
        waiting = self.env["account.analytic.line"]._read_group(
            [
                ("employee_id.company_id", "=", company.id),
                ("employee_id.active", "in", [True, False]),
                ("project_id", "!=", False),
                ("pan_approval_state", "=", "open"),
                ("unit_amount", "!=", 0),
                ("date", ">=", first),
                ("date", "<=", last),
            ],
            ["employee_id"],
            ["unit_amount:sum"],
        )
        for employee, hours in sorted(waiting, key=lambda row: row[0].name or ""):
            approvers = employee._pan_get_approver() or company._pan_administrators()
            for approver in approvers:
                people[approver].append((employee, hours))
        return {user: {"rows": rows} for user, rows in people.items()}

    @api.model
    def _send(self, company, kind, user, first, last, values):
        lang = user.lang or company.partner_id.lang or self.env.lang
        company = company.with_context(lang=lang)
        page = "my-week" if kind == "employee" else "approve-timesheets"
        context = {
            "pan_company": company.name,
            "pan_first": format_date(company.env, first, lang_code=lang),
            "pan_last": format_date(company.env, last, lang_code=lang),
            # Which company, as somebody of more than one lands in another by default.
            "pan_url": f"{company.get_base_url()}/odoo/{page}?day={company._pan_period(kind, last)[0]}&company={company.id}",
        }
        if kind == "employee":
            record = values["employee"]
            email = record.work_email or user.email
            context["pan_written"] = company._pan_format(values["written"])
            context["pan_asked"] = company._pan_format(values["asked"])
        else:
            record = user
            email = user.email
            context["pan_rows"] = [
                (employee.name, company._pan_format(hours))
                for employee, hours in values["rows"]
            ]
        if not email:
            _logger.info("User %s has no address for a timesheet reminder", user.id)
            return
        template = self.env.ref(f"pan_timesheets.mail_template_{kind}")
        # In the queue, and not on the record: what somebody still has to write is not for everybody who opens it.
        template.with_context(**context).send_mail(
            record.id,
            email_values={
                "email_to": email,
                # Nobody else, whatever the template says: with its default recipients the partner gets a second one.
                "recipient_ids": [],
                "email_from": company.email_formatted or self.env.user.email_formatted,
                "model": False,
                "res_id": False,
            },
        )

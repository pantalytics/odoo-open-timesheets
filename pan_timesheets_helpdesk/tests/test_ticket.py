# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from freezegun import freeze_time

from odoo.addons.pan_timesheets.hooks import uninstall_hook as uninstall_app
from odoo.addons.pan_timesheets.tests.common import FRI, MON, TimesheetCase
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..hooks import uninstall_hook

HELPDESK = "helpdesk_mgmt.group_helpdesk_user"


@tagged("post_install", "-at_install")
class TestTicket(TimesheetCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ann.user_id.group_ids += cls.env.ref(HELPDESK)
        cls.team = cls.env["helpdesk.ticket.team"].create(
            {
                "name": "Support",
                "allow_timesheet": True,
                "default_project_id": cls.project.id,
                "company_id": cls.company.id,
            }
        )
        cls.ticket = cls.make_ticket("Printer")
        cls.Timer = cls.env["pan.timesheet.timer"].with_user(cls.ann.user_id)

    @classmethod
    def make_ticket(cls, name, **values):
        return cls.env["helpdesk.ticket"].create(
            {
                "name": name,
                "description": name,
                "team_id": cls.team.id,
                "project_id": cls.project.id,
                "task_id": cls.design.id,
                "company_id": cls.company.id,
                **values,
            }
        )

    def at(self, time):
        return freeze_time(f"2030-01-{time}")

    def start(self, ticket=None, name=False, **values):
        source = {"model": "helpdesk.ticket", "id": (ticket or self.ticket).id}
        return self.Timer.start_timer(name=name, source=source, **values)["timer"]

    def lines(self):
        return self.Line.search([("employee_id", "=", self.ann.id)], order="id")

    def test_start_stop(self):
        """K10: the hours are on the ticket, and on its project and task."""
        timer = self.start()
        self.assertEqual(timer["source"]["name"], self.ticket.display_name)
        self.assertEqual(timer["project"]["id"], self.project.id)
        self.assertEqual(timer["task"]["id"], self.design.id)
        with self.at("11 10:30:00"):
            self.Timer.stop_timer(timer["id"])
        line = self.lines()
        self.assertEqual((line.ticket_id, line.unit_amount), (self.ticket, 1.5))
        self.assertEqual((line.project_id, line.task_id), (self.project, self.design))
        self.assertEqual((line.date, self.ticket.total_hours), (FRI, 1.5))

    def test_adds_up_per_ticket(self):
        """K11: never to an entry of another ticket, or of the same task without one."""
        other = self.make_ticket("Screen")
        for ticket in (self.ticket, other, self.ticket):
            timer = self.start(ticket)
            with self.at("11 10:00:00"):
                self.Timer.stop_timer(timer["id"])
        timer = self.Timer.start_timer(self.project.id, self.design.id)["timer"]
        with self.at("11 10:00:00"):
            self.Timer.stop_timer(timer["id"])
        self.assertEqual(
            [(line.ticket_id, line.unit_amount) for line in self.lines()],
            [(self.ticket, 2), (other, 1), (self.lines().ticket_id.browse(), 1)],
        )

    def test_from_task_to_ticket(self):
        """One timer: starting on a ticket stops the one on a task."""
        timer = self.Timer.start_timer(self.project.id, self.build.id)["timer"]
        with self.at("11 10:00:00"):
            self.start(seen=timer["id"])
        self.assertEqual(self.lines().task_id, self.build)
        self.assertEqual(self.Timer.sudo().search_count([]), 1)

    def test_ticket_moves(self):
        """K14: the ticket decides, also when it goes to another project while the timer runs."""
        timer = self.start()
        other = self.make_project("Other")
        self.ticket.write({"project_id": other.id, "task_id": False})
        # The project a screen sends is not where a ticket goes.
        self.Timer.update_timer(
            timer["id"], self.project.id, self.build.id, "Call back"
        )
        shown = self.Timer.get_timer()
        self.assertEqual((shown["project"]["id"], shown["task"]), (other.id, False))
        with self.at("11 10:00:00"):
            self.Timer.stop_timer(timer["id"])
        line = self.lines()
        self.assertEqual(
            (line.project_id, line.ticket_id, line.name),
            (other, self.ticket, "Call back"),
        )

    def test_ticket_without_project(self):
        """Taken off while the timer runs: the user chooses where the hours go."""
        timer = self.start()
        self.ticket.write({"project_id": False, "task_id": False})
        self.Timer.update_timer(timer["id"], self.project.id, self.build.id, "")
        self.assertEqual(self.Timer.get_timer()["task"]["id"], self.build.id)

    def test_ticket_deleted(self):
        """K15: the time stays."""
        timer = self.start()
        self.ticket.unlink()
        self.env.invalidate_all()
        self.assertFalse(self.Timer.get_timer()["source"])
        with self.at("11 10:00:00"):
            self.Timer.stop_timer(timer["id"])
        self.assertEqual(self.lines().task_id, self.design)

    def test_refused(self):
        """K16: no ticket the user cannot read, and none that takes no timesheets."""
        private = self.make_ticket("Private")
        # Somebody who sees only their own tickets.
        self.bob.user_id.group_ids += self.env.ref(
            "helpdesk_mgmt.group_helpdesk_user_own"
        )
        private.user_id = self.ann.user_id
        source = {"model": "helpdesk.ticket", "id": private.id}
        Timer = self.Timer.with_user(self.bob.user_id)
        with self.assertRaises(AccessError):
            Timer.start_timer(source=source)
        without = self.make_ticket("Without", project_id=False, task_id=False)
        with self.assertRaises(UserError):
            self.start(without)
        self.team.allow_timesheet = False
        with self.assertRaises(UserError):
            self.start()
        self.assertFalse(self.Timer.get_timer())
        self.assertFalse(Timer.get_timer())

    def test_ticket_of_somebody_else_now(self):
        """The ticket went to a colleague: the hours still go there."""
        self.ann.user_id.group_ids -= self.env.ref(HELPDESK)
        self.ann.user_id.group_ids += self.env.ref(
            "helpdesk_mgmt.group_helpdesk_user_own"
        )
        self.ticket.user_id = self.ann.user_id
        timer = self.start()
        self.ticket.user_id = self.bob.user_id
        self.assertFalse(self.ticket.with_user(self.ann.user_id).has_access("read"))
        with self.at("11 10:00:00"):
            self.Timer.stop_timer(timer["id"])
        self.assertEqual(self.lines().ticket_id, self.ticket)

    def test_approved(self):
        """K17: approved hours on a ticket are locked, on the ticket too."""
        line = self.write_hours(self.ann, MON, 1, ticket_id=self.ticket.id)
        self.approve(self.boss, self.ann)
        with self.assertRaises(UserError):
            self.ticket.write({"timesheet_ids": [(1, line.id, {"unit_amount": 5})]})

    def test_uninstall(self):
        """K18: only this part goes: the timer goes on where the ticket was, and says so."""
        timer = self.Timer.browse(self.start()["id"]).sudo()
        self.ticket.write({"project_id": self.make_project("New").id})
        uninstall_hook(self.env)
        self.assertEqual(timer.project_id.name, "New")
        self.assertEqual(timer.name, self.ticket.display_name)
        with self.at("11 10:00:00"):
            uninstall_app(self.env)
        self.assertFalse(timer.exists())
        self.assertEqual(self.hours(self.ann, FRI), [1])

    def test_button(self):
        """K19: one Start on the form, ours."""
        view = self.ticket.with_user(self.ann.user_id).get_view(view_type="form")
        self.assertEqual(view["arch"].count("pan_source_timer"), 1)
        self.assertFalse(self.ticket.with_user(self.ann.user_id).show_time_control)

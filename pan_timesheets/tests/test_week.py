# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import date

from odoo.exceptions import AccessError, UserError

from .common import FRI, MON, SAT, SUN, THU, TUE, USER, WED, TimesheetCase


class TestWeek(TimesheetCase):
    def test_empty_week(self):
        """W01: the own week, with the days and nothing in it."""
        week = self.week(self.ann).get_week()
        self.assertEqual(week["employee"], {"id": self.ann.id, "name": "Ann"})
        self.assertEqual((week["first"], week["last"]), (str(MON), str(SUN)))
        self.assertEqual(week["today"], str(FRI))
        self.assertTrue(week["is_own"])
        self.assertFalse(week["can_approve"])
        self.assertEqual(week["rows"], [])

    def test_type_change_empty(self):
        """W02, W05: type hours, change them, empty the cell."""
        result = self.save(self.ann, self.ann, MON, 7.5)
        self.assertFalse(result["changed"])
        line = self.Line.search([("employee_id", "=", self.ann.id)])
        self.assertEqual(line.unit_amount, 7.5)
        self.assertEqual(line.project_id, self.project)
        self.assertEqual(line.task_id, self.design)
        self.assertEqual(line.user_id, self.ann.user_id)
        self.assertEqual(result["week"]["rows"][0]["cells"][str(MON)]["value"], 7.5)
        self.save(self.ann, self.ann, MON, 6)
        self.assertEqual(self.hours(self.ann, MON), [6])
        self.save(self.ann, self.ann, MON, 0)
        self.assertEqual(self.hours(self.ann, MON), [])

    def test_wrong_values(self):
        """W06: what is no number of hours in a day is refused, whatever the screen sent."""
        for value in (-2, 25, float("nan"), "abc", True):
            with self.subTest(value=value), self.assertRaises(UserError):
                self.save(self.ann, self.ann, MON, value)
        week = self.week(self.ann).get_week()
        with self.assertRaises(UserError):
            self.week(self.ann).save_cell(
                self.ann.id,
                self.project.id,
                self.design.id,
                str(MON),
                week["empty"],
                [{"value": 13}, {"value": 13}],
            )
        self.assertEqual(self.hours(self.ann, MON), [])

    def test_task_of_another_project(self):
        """W04"""
        other = self.make_project("Other")
        week = self.week(self.ann).get_week()
        with self.assertRaises(UserError):
            self.week(self.ann).save_cell(
                self.ann.id,
                other.id,
                self.design.id,
                str(MON),
                week["empty"],
                [{"value": 1}],
            )

    def test_project_without_timesheets(self):
        self.project.allow_timesheets = False
        with self.assertRaises(UserError):
            self.save(self.ann, self.ann, MON, 1)

    def test_several_entries(self):
        """W09: a list of entries is one cell: change one, delete one, add one."""
        one = self.write_hours(self.ann, MON, 2, name="Sketch")
        two = self.write_hours(self.ann, MON, 3, name="Meeting")
        week = self.week(self.ann).get_week()
        cell = week["rows"][0]["cells"][str(MON)]
        self.assertEqual(cell["value"], 5)
        self.week(self.ann).save_cell(
            self.ann.id,
            self.project.id,
            self.design.id,
            str(MON),
            cell["seen"],
            [
                {"id": one.id, "value": 2.5, "name": "Sketches"},
                {"value": 1, "name": "Mail"},
            ],
        )
        self.assertFalse(two.exists())
        self.assertEqual((one.unit_amount, one.name), (2.5, "Sketches"))
        self.assertEqual(self.hours(self.ann, MON), [2.5, 1])

    def test_old_screen(self):
        """W10: what somebody else changed is not overwritten."""
        line = self.write_hours(self.ann, MON, 2)
        seen = self.week(self.ann).get_week()["rows"][0]["cells"][str(MON)]["seen"]
        line.unit_amount = 4
        result = self.save(self.ann, self.ann, MON, 8, seen=seen)
        self.assertTrue(result["changed"])
        self.assertEqual(line.unit_amount, 4)
        self.assertEqual(result["week"]["rows"][0]["cells"][str(MON)]["value"], 4)

    def test_entry_of_somebody_else(self):
        """An id in the call that is not in the cell changes nothing."""
        line = self.write_hours(self.bob, MON, 2)
        week = self.week(self.ann).get_week()
        with self.assertRaises(UserError):
            self.week(self.ann).save_cell(
                self.ann.id,
                self.project.id,
                self.design.id,
                str(MON),
                week["empty"],
                [{"id": line.id, "value": 8}],
            )
        self.assertEqual(line.unit_amount, 2)

    def test_copy(self):
        """W07, W08: on empty days the person works, once."""
        for day, hours in ((MON, 8), (TUE, 4), (WED, 6), (SAT, 3)):
            self.write_hours(self.ann, day, hours, name="Work")
        self.write_hours(self.ann, TUE, -1, name="Correction")
        self.write_hours(self.ann, TUE, 2, name="More")
        closed = self.env["project.task"].create(
            {"name": "Done", "project_id": self.project.id}
        )
        self.write_hours(self.ann, THU, 5, task=closed)
        closed.state = "1_done"
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Off",
                "calendar_id": self.calendar.id,
                "resource_id": self.ann.resource_id.id,
                "company_id": self.company.id,
                "date_from": "2030-01-15 22:00:00",
                "date_to": "2030-01-16 22:00:00",
            }
        )
        self.write_hours(self.ann, "2030-01-14", 1, task=self.build)
        result = self.week(self.ann).copy_last_week(self.ann.id, "2030-01-14")
        self.assertEqual(result["copied"], 2)
        self.assertEqual(sum(result["skipped"].values()), 4, "Every other entry")
        self.assertEqual(self.hours(self.ann, "2030-01-14"), [1])
        self.assertEqual(self.hours(self.ann, "2030-01-15"), [4, 2])
        self.assertEqual(self.hours(self.ann, "2030-01-16"), [], "Time off")
        self.assertEqual(self.hours(self.ann, "2030-01-17"), [], "A closed task")
        self.assertEqual(self.hours(self.ann, "2030-01-19"), [], "Saturday")
        copied = self.Line.search(
            [("employee_id", "=", self.ann.id), ("date", "=", "2030-01-15")]
        )
        self.assertEqual(set(copied.mapped("name")), {"Work", "More"})
        again = self.week(self.ann).copy_last_week(self.ann.id, "2030-01-14")
        self.assertEqual(again["copied"], 0)

    def test_copy_says_why(self):
        """W31: what is not copied is counted by its reason, and only an empty week has nothing."""
        self.assertEqual(self.copy_reasons(), (0, {}))
        archived = self.make_project("Old")
        old = self.env["project.task"].create(
            {"name": "Old", "project_id": archived.id}
        )
        self.write_hours(self.ann, MON, 1)
        self.write_hours(self.ann, TUE, 2)
        self.write_hours(self.ann, WED, 3, task=old)
        self.write_hours(self.ann, FRI, 4)
        self.write_hours(self.ann, SAT, 5)
        archived.active = False
        self.write_hours(self.ann, "2030-01-14", 8)
        self.env["pan.timesheet.approval"]._close(
            self.ann, date(2030, 1, 15), date(2030, 1, 15)
        )
        reasons = {"taken": 1, "approved": 1, "not_in_use": 1, "no_working_day": 1}
        self.assertEqual(self.copy_reasons(), (1, reasons))
        self.assertEqual(self.copy_reasons(), (0, {**reasons, "taken": 2}))

    def copy_reasons(self):
        result = self.week(self.ann).copy_last_week(self.ann.id, "2030-01-14")
        return result["copied"], result["skipped"]

    def test_undo_copy(self):
        """W18: Undo takes the copied entries away, unless somebody changed them."""
        self.write_hours(self.ann, MON, 8)
        self.write_hours(self.ann, TUE, 6)
        self.write_hours(self.ann, "2030-01-16", 1)
        Week = self.week(self.ann)
        args = (self.ann.id, "2030-01-14")
        undo = Week.copy_last_week(*args)["undo"]
        self.assertEqual(len(undo), 2)
        with self.assertRaises(AccessError):
            self.week(self.bob).undo_copy(*args, undo)
        self.assertEqual(Week.undo_copy(*args, undo)["kept"], 0)
        self.assertEqual(self.hours(self.ann, "2030-01-14"), [])
        self.assertEqual(self.hours(self.ann, "2030-01-16"), [1])

    def test_undo_copy_after_a_change(self):
        """W27: what somebody changed since stays and is counted, the others go; so do other hours, whatever is asked."""
        self.write_hours(self.ann, MON, 8)
        self.write_hours(self.ann, TUE, 6)
        self.write_hours(self.ann, WED, 5)
        Week = self.week(self.ann)
        args = (self.ann.id, "2030-01-14")
        undo = Week.copy_last_week(*args)["undo"]
        self.save(self.ann, self.ann, "2030-01-14", 3)
        self.Line.browse(undo[2][0]).unlink()
        mine = self.write_hours(self.ann, "2030-01-17", 2)
        result = Week.undo_copy(*args, [*undo, [mine.id, "x"]])
        self.assertEqual(result["kept"], 2)
        self.assertEqual(self.hours(self.ann, "2030-01-14"), [3])
        self.assertEqual(self.hours(self.ann, "2030-01-15"), [])
        self.assertEqual(self.hours(self.ann, "2030-01-17"), [2])

    def test_lock_reason(self):
        """W28: the screen says what locks an entry."""
        self.write_hours(self.ann, MON, 8)
        self.approve(self.boss, self.ann)
        self.write_hours(self.ann, "2030-01-15", 1)
        reasons = []
        for day in (MON, "2030-01-15"):
            week = self.week(self.ann).get_week(self.ann.id, str(day))
            reasons.append(week["rows"][0]["cells"][str(day)]["lines"][0]["reason"])
        self.assertEqual(reasons, ["Approved", ""])

    def test_copy_flexible(self):
        """W26: with flexible hours only a whole day off is skipped, not the days after the week is full."""
        self.ann.resource_calendar_id = self.env["resource.calendar"].create(
            {
                "name": "Flexible",
                "company_id": self.company.id,
                "tz": "Europe/Amsterdam",
                "schedule_type": "flexible",
                "hours_per_day": 8,
                "hours_per_week": 32,
            }
        )
        for day in (TUE, WED, THU, FRI):
            self.write_hours(self.ann, day, 8)
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Off",
                "resource_id": self.ann.resource_id.id,
                "company_id": self.company.id,
                "date_from": "2030-01-15 23:00:00",
                "date_to": "2030-01-16 22:59:59",
            }
        )
        self.week(self.ann).copy_last_week(self.ann.id, "2030-01-14")
        copied = self.Line.search([("date", ">", SUN)], order="date").mapped("date")
        self.assertEqual([day.day for day in copied], [15, 17, 18])

    def test_correction(self):
        """W19: a correction below zero, made in a list, does not block its cell, and a new one is still refused."""
        self.write_hours(self.ann, MON, 8)
        less = self.write_hours(self.ann, MON, -2, name="Break")
        cell = self.week(self.ann).get_week()["rows"][0]["cells"][str(MON)]
        entries = [
            {"id": line["id"], "value": line["value"], "name": line["name"]}
            for line in cell["lines"]
        ]
        entries[0]["value"] = 7
        place = (self.ann.id, self.project.id, self.design.id, str(MON))
        self.week(self.ann).save_cell(*place, cell["seen"], entries)
        self.assertEqual(self.hours(self.ann, MON), [7, -2])
        cell = self.week(self.ann).get_week()["rows"][0]["cells"][str(MON)]
        entries[1]["value"] = -3
        with self.assertRaises(UserError):
            self.week(self.ann).save_cell(*place, cell["seen"], entries)
        self.assertEqual(less.unit_amount, -2)

    def test_description_without_hours(self):
        """W20: it is not thrown away in silence."""
        with self.assertRaises(UserError):
            self.save(self.ann, self.ann, MON, 0, name="Call")

    def test_out_of_reach(self):
        """W21: hours on a project somebody left are shown and locked, also against deleting them."""
        private = self.make_project("Secret", privacy_visibility="followers")
        partner = self.ann.user_id.partner_id
        private.message_subscribe(partner.ids)
        line = self.write_hours(
            self.ann, MON, 2, task=self.env["project.task"], project_id=private.id
        )
        self.write_hours(self.ann, MON, 1)
        rows = self.week(self.ann).get_week()["rows"]
        self.assertEqual([row["locked"] for row in rows], [False, False])
        private.message_unsubscribe(partner.ids)
        self.env.invalidate_all()
        row, other = self.week(self.ann).get_week()["rows"]
        self.assertEqual((row["locked"], other["locked"]), (True, False))
        cell = row["cells"][str(MON)]
        self.assertTrue(cell["lines"][0]["locked"])
        self.assertEqual(cell["value"], 2)
        for value in (0, 3):
            with self.subTest(value=value), self.assertRaises(UserError):
                self.week(self.ann).save_cell(
                    self.ann.id,
                    private.id,
                    False,
                    str(MON),
                    cell["seen"],
                    [{"id": line.id, "value": value, "name": ""}],
                )
        self.week(self.ann).save_cell(
            self.ann.id, private.id, False, str(MON), cell["seen"], []
        )
        self.assertEqual(line.unit_amount, 2)

    def test_suggested_rows(self):
        """W01: the projects of last week are there to type in, those of a closed task are not."""
        self.write_hours(self.ann, MON, 8)
        self.write_hours(self.ann, MON, 1, task=self.build)
        self.build.state = "1_done"
        week = self.week(self.ann).get_week(False, "2030-01-14")
        self.assertEqual([row["task"]["name"] for row in week["rows"]], ["Design"])
        self.assertEqual(week["rows"][0]["cells"], {})
        # Somebody else's week is as they wrote it.
        week = self.week(self.boss).get_week(self.ann.id, "2030-01-14")
        self.assertEqual(week["rows"], [])

    def test_days(self):
        """W13: a company that writes days."""
        self.company.timesheet_encode_uom_id = self.env.ref("uom.product_uom_day")
        result = self.save(self.ann, self.ann, MON, 0.5)
        self.assertEqual(self.hours(self.ann, MON), [4])
        week = result["week"]
        self.assertEqual(week["unit"], "days")
        self.assertEqual(week["rows"][0]["cells"][str(MON)]["value"], 0.5)
        self.assertEqual(week["days"][0]["expected"], 1)
        with self.assertRaises(UserError):
            self.save(self.ann, self.ann, MON, 4)

    def test_week_start(self):
        """W14: the week of the company, whatever language somebody reads."""
        self.env["res.lang"]._activate_lang("en_US")
        self.env["res.lang"]._activate_lang("nl_NL")
        self.env.ref("base.lang_en").week_start = "7"
        self.assertEqual(self.company.pan_week_start, "1")
        for lang in ("en_US", "nl_NL"):
            week = self.week(self.ann).with_context(lang=lang).get_week(False, str(MON))
            self.assertEqual((week["first"], week["last"]), (str(MON), str(SUN)))
        self.write_hours(self.ann, MON, 1)
        self.approve(self.boss, self.ann)
        self.company.pan_week_start = "7"
        week = self.week(self.ann).get_week(False, str(MON))
        self.assertEqual((week["first"], week["last"]), ("2030-01-06", "2030-01-12"))
        closed = [day["date"] for day in week["days"] if day["closed"]]
        self.assertEqual(closed, [str(day) for day in (MON, TUE, WED, THU, FRI)])
        american = self.env["res.partner"].create({"name": "US", "lang": "en_US"})
        other = self.env["res.company"].create(
            {"name": "US", "partner_id": american.id}
        )
        self.assertEqual(other.pan_week_start, "7")

    def test_who_sees_whose_week(self):
        """W15, W16: the own week, and that of who you approve."""
        self.write_hours(self.ann, MON, 2)
        for stranger in (self.bob, self.eve):
            with self.subTest(stranger=stranger.name), self.assertRaises(AccessError):
                self.week(stranger).get_week(self.ann.id)
            with self.subTest(stranger=stranger.name), self.assertRaises(AccessError):
                self.week(stranger).copy_last_week(self.ann.id, str(MON))
        week = self.week(self.boss).get_week(self.ann.id)
        self.assertFalse(week["is_own"])
        self.assertTrue(week["can_approve"])
        self.save(self.boss, self.ann, MON, 3)
        line = self.Line.search([("employee_id", "=", self.ann.id)])
        self.assertEqual(line.unit_amount, 3)
        self.save(self.boss, self.ann, TUE, 1)
        self.assertEqual(self.hours(self.ann, TUE), [1])

    def test_private_project(self):
        """The approver sees the total, also of hours on a project they are not on."""
        private = self.make_project("Secret", privacy_visibility="followers")
        private.message_subscribe(self.ann.user_id.partner_id.ids)
        self.write_hours(
            self.ann, MON, 2, task=self.env["project.task"], project_id=private.id
        )
        self.assertEqual(self.team_row(self.boss, self.ann)["value"], 2)
        week = self.week(self.boss).get_week(self.ann.id)
        self.assertEqual(week["rows"][0]["cells"][str(MON)]["value"], 2)

    def test_no_employee(self):
        """W17"""
        user = self.make_user("Nobody", USER)
        week = self.env["pan.timesheet.week"].with_user(user).get_week()
        self.assertFalse(week["employee"])

    def test_no_access(self):
        user = self.make_user("Outsider", "base.group_user")
        with self.assertRaises(AccessError):
            self.env["pan.timesheet.week"].with_user(user).get_week()

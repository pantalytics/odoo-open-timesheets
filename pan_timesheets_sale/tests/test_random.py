# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import os
import random

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import RuleCase

# By hand with more of them: PAN_SERIES=500 PAN_SEED=7
SERIES = int(os.environ.get("PAN_SERIES", 4))
SEED = int(os.environ.get("PAN_SEED", 45))


@tagged("post_install", "-at_install")
class TestRandom(RuleCase):
    """What nobody thought of for the tables of test_rule.py."""

    def make(self, dice, opened):
        """A series aimed at what goes wrong: hours opened again, invoices posted again, and periods."""
        steps = ["a8", "invoice"]
        if dice.random() < 0.6:
            steps += ["credit:0=2"] * (dice.random() < 0.3)
            steps += ["cancel:0", "redo:a", "repost:0"]
            if dice.random() < 0.7:
                steps += [f"b{dice.choice([1, 4])}", f"invoice:{dice.choice('abc')}"]
        for __ in range(dice.randrange(2, 7)):
            day, number = dice.choice("abc"), dice.randrange(3)
            hours = dice.choice([1, 2, 3, 4, 8])
            again = "open" if opened else "redo"
            written = day.upper() if opened and dice.random() < 0.5 else day
            steps += dice.choice(
                [
                    [f"{written}{hours}"],
                    [f"{written}{hours}", f"change:{written}={hours + 1}"],
                    ["invoice"],
                    [f"invoice:{day}"],
                    [f"invoice:{day}"],
                    ["draft"],
                    [f"credit:{number}={dice.choice([1, 2])}"],
                    [f"cancel:{number}"],
                    [f"modify:{number}"],
                    [f"cancel:{number}", f"{again}:{day}", f"repost:{number}"]
                    + [f"modify:{number}"],
                    [f"cancel:{number}", f"{again}:{day}", f"repost:{number}"],
                    [f"repost:{number}"],
                    [f"{again}:{day}"],
                    [f"approve:{written}"],
                ]
            )
        return steps

    def try_step(self, step, plain):
        """Whether it can be done now, as far as people can."""
        name, __, value = step.replace(":", "=").partition("=")
        if name in ("credit", "cancel", "repost", "modify"):
            number = int(value.partition("=")[0])
            if number >= len(self.invoices):
                return False
            invoice = self.invoices[number]
            if name == "credit":
                left = invoice.invoice_line_ids.quantity
                left -= sum(
                    invoice.reversal_move_ids.invoice_line_ids.mapped("quantity")
                )
                if invoice.state != "posted" or invoice.move_type != "out_invoice":
                    return False
                if left < float(value.partition("=")[2]):
                    return False
            if name == "modify":
                return self.try_modify(invoice, step, plain)
            if (name == "repost") != (invoice.state == "cancel") and name != "credit":
                return False
        letter = value.partition("=")[0]
        if name in ("approve", "open", "redo", "change"):
            if letter not in self.entries:
                return False
            line = self.entries[letter]
            state = line.pan_approval_state
            # Changed after an invoice Odoo keeps the link to it, and we do not: test_rule.py has those.
            if name == "change" and (
                line.timesheet_invoice_id or line.sudo().pan_earlier_invoice_ids
            ):
                return False
            if not plain and name != "change":
                if (state == "open") != (name == "approve"):
                    return False
        try:
            with self.env.cr.savepoint():
                if name == "change" and not plain and state == "approved":
                    self.reopen(line)
                    self.do(step, plain)
                    self.approve(line)
                else:
                    self.do(step, plain)
                self.env.flush_all()
        except UserError:
            self.env.invalidate_all()
            return False
        return True

    def try_modify(self, invoice, step, plain):
        """Odoo offers it for an invoice that is posted; here without a credit note yet."""
        if invoice.state != "posted" or invoice.move_type != "out_invoice":
            return False
        if invoice.reversal_move_ids:
            return False
        self.do(step, plain)
        self.env.flush_all()
        return True

    def test_all_approved(self):
        """I25: after every step the numbers are those of Odoo's own code, that knows no open hours."""
        dice = random.Random(SEED)
        for __ in range(SERIES):
            steps = self.make(dice, opened=False)
            with self.subTest(steps=" ".join(steps)):
                done, ours = [], []
                self.start("", plain=False)
                for step in steps:
                    if self.try_step(step, plain=False):
                        done.append(step)
                        ours.append(self.numbers())
                    self.write_on_order(5, self.get_day(dice.choice("abc")))
                odoo = []
                self.start("", plain=True)
                for step in done:
                    self.assertTrue(self.try_step(step, plain=True), step)
                    odoo.append(self.numbers())
                self.assertEqual(
                    list(zip(done, ours, strict=True)),
                    list(zip(done, odoo, strict=True)),
                )

    def add_up(self, check):
        return sum(self.item.timesheet_ids.filtered(check).mapped("unit_amount"))

    def test_opened(self):
        """I25: with open hours around, do_invoice sees that none of them get a new invoice; approved hours can always
        be invoiced, once."""
        dice = random.Random(SEED)
        for __ in range(SERIES):
            steps = self.make(dice, opened=True)
            with self.subTest(steps=" ".join(steps)):
                self.start("", plain=False)
                for step in steps:
                    self.check_step(step)
                for line in self.item.timesheet_ids:
                    if line.pan_approval_state == "open":
                        self.approve(line)
                for __ in range(3):
                    self.check_step("invoice")
                delivered, invoiced, __ = self.numbers()
                self.assertEqual(delivered, self.add_up(lambda line: True))
                self.assertEqual(invoiced, delivered)

    def check_step(self, step):
        def is_approved(line):
            return line.pan_approval_state == "approved"

        lines = self.item.timesheet_ids
        free = lines.filtered(is_approved) - lines._pan_get_on_invoice()
        before = self.item.qty_invoiced
        done = self.try_step(step, plain=False)
        __, invoiced, __ = self.numbers()
        if done and step.startswith(("invoice", "draft")):
            most = max(
                sum(free.mapped("unit_amount")), self.add_up(is_approved) - before
            )
            self.assertLessEqual(invoiced - before, max(0, most) + 0.001, step)
            written = self.add_up(lambda line: True)
            if before <= written:
                self.assertLessEqual(invoiced, written, step)

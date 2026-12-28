# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import re

import polib

from odoo.tests import TransactionCase, tagged
from odoo.tools import file_path
from odoo.tools.translate import TranslationModuleReader


@tagged("post_install", "-at_install")
class TestDutch(TransactionCase):
    module = "pan_timesheets_attendance"

    def test_every_text_has_dutch(self):
        """A new label or error without Dutch stops here. Add it to i18n/nl.po."""
        path = file_path(f"{self.module}/i18n/nl.po")
        dutch = {e.msgid: e for e in polib.pofile(path) if not e.obsolete}
        missing = set()
        for _module, _type, _name, _id, source, *_rest in TranslationModuleReader(
            self.env.cr, modules=[self.module]
        ):
            entry = dutch.get(source)
            if not entry or not entry.msgstr or entry.fuzzy:
                missing.add(source)
                continue
            places = [re.findall(r"%(?:\(\w+\))?s", x) for x in (source, entry.msgstr)]
            self.assertEqual(*map(sorted, places), source)
        self.assertFalse(missing)

# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""What tells our own code from everybody else's.

A key in the context cannot do that alone: anybody can send one over RPC. The value has to be
this very object, and that cannot be sent.
"""

KEY = "pan_timesheets_own"
_OWN = object()


def own(records):
    """The records as our methods write them, after they checked who asks."""
    return records.sudo().with_context(**{KEY: _OWN})


def is_own(env):
    return env.context.get(KEY) is _OWN

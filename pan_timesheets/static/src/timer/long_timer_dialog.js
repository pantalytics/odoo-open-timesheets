// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, useState } from "@odoo/owl";
import { useAutofocus } from "@web/core/utils/hooks";
import { Dialog } from "@web/core/dialog/dialog";
import { deserializeDate } from "@web/core/l10n/dates";
import { formatValue, MOST_HOURS, parseValue, wrongReason } from "../format";

/** A timer that ran very long was probably forgotten: how long was it? */
export class LongTimerDialog extends Component {
    static template = "pan_timesheets.LongTimerDialog";
    static components = { Dialog };
    static props = {
        place: String,
        seconds: Number,
        day: String,
        onConfirm: Function,
        onDiscard: Function,
        close: Function,
    };

    setup() {
        this.state = useState({ text: "", wrong: "" });
        useAutofocus();
    }

    get ran() {
        return formatValue(this.props.seconds / 3600, "hours");
    }

    /** The hours go to the day it was started, which is not always today. */
    get day() {
        return deserializeDate(this.props.day).toFormat("cccc d MMMM");
    }

    /** Asks first, on top of this: who changes their mind is still here. */
    discard() {
        this.props.onDiscard(this.props.close);
    }

    async confirm() {
        const hours = parseValue(this.state.text, "hours");
        this.state.wrong = wrongReason(hours || null, "hours", MOST_HOURS);
        if (!this.state.wrong) {
            await this.props.onConfirm(hours);
            this.props.close();
        }
    }
}

// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, useState } from "@odoo/owl";
import { DateTimeInput } from "@web/core/datetime/datetime_input";
import { Dialog } from "@web/core/dialog/dialog";
import { deserializeDate, serializeDate } from "@web/core/l10n/dates";

/** The day of the timer was approved while it ran: on which day do its hours go? */
export class ClosedDayDialog extends Component {
    static template = "pan_timesheets.ClosedDayDialog";
    static components = { DateTimeInput, Dialog };
    // The approved day, and the next one that is open.
    static props = { day: String, next: String, onConfirm: Function, close: Function };

    setup() {
        this.state = useState({ day: deserializeDate(this.props.next) });
    }

    get approved() {
        return deserializeDate(this.props.day).toFormat("cccc d MMMM");
    }

    async confirm() {
        await this.props.onConfirm(serializeDate(this.state.day));
        this.props.close();
    }
}

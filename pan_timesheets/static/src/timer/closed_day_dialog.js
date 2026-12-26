// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, useState } from "@odoo/owl";
import { DateTimeInput } from "@web/core/datetime/datetime_input";
import { Dialog } from "@web/core/dialog/dialog";
import { deserializeDate, serializeDate } from "@web/core/l10n/dates";
import { formatValue } from "../format";

/** The day of the timer was approved while it ran: on which day do its hours go? */
export class ClosedDayDialog extends Component {
    static template = "pan_timesheets.ClosedDayDialog";
    static components = { DateTimeInput, Dialog };
    // The approved day, and the nearest open one until today when there is one.
    static props = {
        place: String,
        hours: Number,
        day: String,
        nearest: [String, { value: false }, { value: null }],
        onConfirm: Function,
        close: Function,
    };

    setup() {
        const { nearest } = this.props;
        this.state = useState({ day: nearest ? deserializeDate(nearest) : false });
    }

    get approved() {
        return deserializeDate(this.props.day).toFormat("cccc d MMMM");
    }

    /** With the weekday: it can be a week ago. */
    get chosen() {
        return this.state.day ? this.state.day.toFormat("cccc d MMMM") : "";
    }

    get hours() {
        return formatValue(this.props.hours, "hours");
    }

    async confirm() {
        await this.props.onConfirm(serializeDate(this.state.day));
        this.props.close();
    }
}

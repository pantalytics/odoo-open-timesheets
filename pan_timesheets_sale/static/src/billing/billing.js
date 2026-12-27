// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { deserializeDate } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { formatValue } from "@pan_timesheets/format";
import { TimesheetWeek } from "@pan_timesheets/week/week";

const formatMonth = (day) => deserializeDate(day).toFormat("LLLL yyyy");
const getPicture = ({ id }) => `/web/image/hr.employee.public/${id}/avatar_128`;

/** Who is ahead, by their billable hours against their target or by all their hours. */
export class Leaderboard extends Component {
    static template = "pan_timesheets_sale.Leaderboard";
    static components = { Dialog };
    static props = { board: Object, close: Function };

    setup() {
        this.state = useState({ kind: "rate" });
        this.getPicture = getPicture;
    }

    get title() {
        return _t("Leaderboard, %s", formatMonth(this.props.board.month));
    }

    get people() {
        return this.props.board[this.state.kind];
    }

    format(value) {
        return formatValue(value, this.props.board.unit);
    }
}

/** The billable hours of the month against the target, above the week. */
export class BillingRate extends Component {
    static template = "pan_timesheets_sale.BillingRate";
    static props = { billing: Object, unit: String };

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.getPicture = getPicture;
        this.state = useState({ isBusy: false });
    }

    get month() {
        return formatMonth(this.props.billing.month);
    }

    format(value) {
        return formatValue(value, this.props.unit);
    }

    async openLeaderboard() {
        if (this.state.isBusy) {
            return;
        }
        this.state.isBusy = true;
        try {
            const args = [this.props.billing.month, "month"];
            const board = await this.orm.call("pan.timesheet.week", "get_leaderboard", args);
            this.dialog.add(Leaderboard, { board });
        } finally {
            this.state.isBusy = false;
        }
    }
}

patch(TimesheetWeek, {
    components: { ...TimesheetWeek.components, BillingRate },
});

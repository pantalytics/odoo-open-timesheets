// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

/** What was typed and is not saved: discard it, or stay. */
export class NotSavedDialog extends ConfirmationDialog {
    static template = "pan_timesheets.NotSavedDialog";
}

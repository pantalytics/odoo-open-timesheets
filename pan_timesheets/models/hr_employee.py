# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain

from .res_company import ADMINISTRATOR

APPROVER = "hr_timesheet.group_hr_timesheet_approver"


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    pan_timesheet_approver_id = fields.Many2one(
        "res.users",
        "Timesheet Approver",
        domain=lambda self: [
            ("share", "=", False),
            ("company_ids", "in", self.env.companies.ids),
        ],
        tracking=True,
        help="Needs the right User: all timesheets. Without an approver the manager approves, when that user has this "
        "right. Otherwise the Timesheets Administrators do.",
    )

    @api.constrains("pan_timesheet_approver_id", "company_id")
    def _check_pan_timesheet_approver_id(self):
        for employee in self:
            user = employee.pan_timesheet_approver_id
            if user and not user.has_group(APPROVER):
                raise ValidationError(
                    self.env._(
                        "%s needs the right User: all timesheets to approve hours.",
                        user.name,
                    )
                )
            if user and employee.company_id not in user.sudo().company_ids:
                raise ValidationError(
                    self.env._(
                        "%(user)s has no access to %(company)s, the company of %(employee)s.",
                        user=user.name,
                        company=employee.company_id.name,
                        employee=employee.name,
                    )
                )

    @api.ondelete(at_uninstall=False)
    def _unlink_except_pan_approved(self):
        if (
            self.env["account.analytic.line"]
            .sudo()
            .search_count(
                [
                    ("employee_id", "in", self.ids),
                    ("pan_approval_state", "=", "approved"),
                ],
                limit=1,
            )
        ):
            raise UserError(
                self.env._(
                    "Employees with approved hours cannot be deleted. Archive them instead."
                )
            )

    # Who approves whom

    @api.model
    def _pan_approvable_domain(self):
        """The employees whose hours this user approves, in the companies that are on."""
        user = self.env.user
        companies = Domain("company_id", "in", self.env.companies.ids)
        if user.has_group(ADMINISTRATOR):
            return companies
        if not user.has_group(APPROVER):
            return Domain.FALSE
        return (
            companies
            & Domain("user_id", "!=", user.id)
            & (
                Domain("pan_timesheet_approver_id", "=", user.id)
                | (
                    Domain("pan_timesheet_approver_id", "=", False)
                    & Domain("parent_id.user_id", "=", user.id)
                )
            )
        )

    def _pan_get_approvable(self):
        """Those of these whose hours this user approves."""
        return (
            self.sudo()
            .with_context(active_test=False)
            .search(Domain("id", "in", self.ids) & self._pan_approvable_domain())
        )

    def _pan_check_can_approve(self):
        refused = self - self._pan_get_approvable()
        if refused:
            raise AccessError(
                self.env._(
                    "You do not approve the hours of %s.",
                    ", ".join(refused.sudo().mapped("name")),
                )
            )

    def _pan_get_approver(self):
        """The user who is asked to approve: nobody when that person has no right to, or is the employee."""
        self.ensure_one()
        employee = self.sudo()
        user = employee.pan_timesheet_approver_id or employee.parent_id.user_id
        if (
            not user.active
            or not user.has_group(APPROVER)
            or employee.company_id not in user.company_ids
        ):
            return user.browse()
        if user == employee.user_id and not user.has_group(ADMINISTRATOR):
            return user.browse()
        return user


class HrEmployeePublic(models.Model):
    _inherit = "hr.employee.public"

    pan_timesheet_approver_id = fields.Many2one(
        "res.users",
        "Timesheet Approver",
        compute="_compute_pan_timesheet_approver_id",
    )

    def _compute_pan_timesheet_approver_id(self):
        self._compute_from_employee("pan_timesheet_approver_id")

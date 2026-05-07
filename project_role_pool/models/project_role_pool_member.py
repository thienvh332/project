from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class ProjectRolePoolMember(models.Model):
    _name = "project.role.pool.member"
    _description = "Project Role Pool Member"
    _order = "project_id, pool_id"

    pool_id = fields.Many2one(
        "project.role.pool", required=True, ondelete="restrict", index=True
    )
    user_id = fields.Many2one(
        "res.users", required=True, ondelete="cascade", index=True
    )
    project_id = fields.Many2one(
        "project.project", required=True, ondelete="cascade", index=True
    )
    added_by = fields.Many2one(
        "res.users",
        default=lambda self: self.env.user,
        ondelete="set null",
    )
    date_added = fields.Datetime(default=fields.Datetime.now)
    hierarchy_level = fields.Integer(
        related="pool_id.hierarchy_level", string="Level"
    )
    can_write_project = fields.Boolean(compute="_compute_write_caps", store=True)
    can_unlink_project = fields.Boolean(compute="_compute_write_caps", store=True)
    can_write_task = fields.Boolean(compute="_compute_write_caps", store=True)
    can_unlink_task = fields.Boolean(compute="_compute_write_caps", store=True)

    _sql_constraints = [
        (
            "unique_member",
            "UNIQUE(project_id, user_id, pool_id)",
            "User already assigned to this pool in the project.",
        ),
    ]

    @api.depends(
        "pool_id.capability_group_ids",
        "pool_id.capability_group_ids.model_access",
        "pool_id.capability_group_ids.model_access.perm_write",
        "pool_id.capability_group_ids.model_access.perm_unlink",
        "pool_id.capability_group_ids.model_access.model_id",
    )
    def _compute_write_caps(self):
        for member in self:
            can_write_proj = False
            can_write_task = False
            can_unlink_proj = False
            can_unlink_task = False
            for group in member.pool_id.capability_group_ids:
                for access in group.sudo().model_access:
                    model = access.model_id.model
                    if model == "project.project":
                        if access.perm_write:
                            can_write_proj = True
                        if access.perm_unlink:
                            can_unlink_proj = True
                    if model == "project.task":
                        if access.perm_write:
                            can_write_task = True
                        if access.perm_unlink:
                            can_unlink_task = True
            member.can_write_project = can_write_proj
            member.can_unlink_project = can_unlink_proj
            member.can_write_task = can_write_task
            member.can_unlink_task = can_unlink_task

    # ------------------------------------------------------------------ #
    # Helpers                                                              #
    # ------------------------------------------------------------------ #

    def _is_god_mode(self):
        return (
            self.env.su
            or self.env.user.has_group("base.group_system")
            or self.env.user.has_group("project.group_project_manager")
        )

    # ------------------------------------------------------------------ #
    # Guards                                                               #
    # ------------------------------------------------------------------ #

    def _check_hierarchy(self, project_id, pool):
        """Require caller to hold a strictly lower level number on same project."""
        if self._is_god_mode():
            return
        current = self.sudo().search([
            ("project_id", "=", project_id),
            ("user_id", "=", self.env.uid),
        ])
        if not current:
            raise ValidationError(
                self.env._("You must be a pool member of this project to assign roles.")
            )
        user_min_level = min(current.mapped("pool_id.hierarchy_level"))
        if user_min_level >= pool.hierarchy_level:
            raise ValidationError(
                self.env._(
                    "Your hierarchy level (%(current)s) is not high enough to assign "
                    "'%(pool)s' (level %(target)s). You need a lower level number.",
                    current=user_min_level,
                    pool=pool.name,
                    target=pool.hierarchy_level,
                )
            )

    def _check_last_master_admin(self):
        """Block removal of the last unique user from the PPM Master Admin pool."""
        user_has_other = self.sudo().search([
            ("pool_id", "=", self.pool_id.id),
            ("user_id", "=", self.user_id.id),
            ("id", "!=", self.id),
        ], limit=1)
        if user_has_other:
            return
        other_users = self.sudo().search([
            ("pool_id", "=", self.pool_id.id),
            ("user_id", "!=", self.user_id.id),
        ], limit=1)
        if not other_users:
            raise UserError(
                self.env._("Cannot remove the last active member from the PPM Master Admin pool.")
            )

    # ------------------------------------------------------------------ #
    # Provisioning                                                         #
    # ------------------------------------------------------------------ #

    def _provision(self, user, project):
        self.env["res.users"].browse(user.id)._sync_ppm_base_group()
        if project:
            self._sync_project_subscription(user, project)
        self.env.registry.clear_cache()

    def _deprovision(self, user, project):
        self.env["res.users"].browse(user.id)._sync_ppm_base_group()
        if project:
            self._sync_project_subscription(user, project)
        self.env.registry.clear_cache()

    def _sync_project_subscription(self, user, project):
        """Subscribe/unsubscribe user and set privacy_visibility = 'followers'.

        Leverages Odoo's built-in task_visibility_rule (base.group_user) which
        restricts task access to followers of 'followers' projects. Combined with
        our PPM ir.rules, this prevents base.group_user rules from leaking access
        to non-pool members.
        """
        has_membership = bool(self.sudo().search([
            ("user_id", "=", user.id),
            ("project_id", "=", project.id),
        ], limit=1))
        project_sudo = project.sudo()
        if has_membership:
            project_sudo.message_subscribe(partner_ids=[user.partner_id.id])
            if project_sudo.privacy_visibility != "followers":
                project_sudo.write({"privacy_visibility": "followers"})
        else:
            project_sudo.message_unsubscribe(partner_ids=[user.partner_id.id])

    def _fanout_master_admin(self):
        """Create pool.member records for master admin member on all other projects."""
        all_projects = self.env["project.project"].sudo().search([
            ("id", "!=", self.project_id.id)
        ])
        existing_ids = self.sudo().search([
            ("pool_id", "=", self.pool_id.id),
            ("user_id", "=", self.user_id.id),
        ]).mapped("project_id").ids
        to_create = [
            {
                "pool_id": self.pool_id.id,
                "user_id": self.user_id.id,
                "project_id": p.id,
                "added_by": self.added_by.id,
            }
            for p in all_projects
            if p.id not in existing_ids
        ]
        if to_create:
            self.with_context(ppm_no_checks=True).create(to_create)

    # ------------------------------------------------------------------ #
    # ORM overrides                                                        #
    # ------------------------------------------------------------------ #

    @api.model_create_multi
    def create(self, vals_list):
        no_checks = self.env.context.get("ppm_no_checks")
        if not no_checks:
            for vals in vals_list:
                pool = self.env["project.role.pool"].browse(vals.get("pool_id"))
                self._check_hierarchy(vals.get("project_id"), pool)

        records = super().create(vals_list)

        if not no_checks:
            for rec in records:
                if rec.pool_id.is_ppm_master_admin:
                    rec._fanout_master_admin()

        for rec in records:
            self._provision(rec.user_id, rec.project_id)

        return records

    def write(self, vals):
        no_checks = self.env.context.get("ppm_no_checks")
        if not no_checks and "pool_id" in vals:
            new_pool = self.env["project.role.pool"].browse(vals["pool_id"])
            for rec in self:
                self._check_hierarchy(rec.project_id.id, new_pool)

        old = {r.id: (r.user_id, r.project_id) for r in self}
        res = super().write(vals)
        if "user_id" in vals or "pool_id" in vals:
            for rec in self:
                old_user, old_project = old[rec.id]
                self._deprovision(old_user, old_project)
                self._provision(rec.user_id, rec.project_id)
        return res

    def unlink(self):
        if not self._is_god_mode():
            for rec in self:
                self._check_hierarchy(rec.project_id.id, rec.pool_id)

        for rec in self:
            if rec.pool_id.is_ppm_master_admin:
                rec._check_last_master_admin()

        context_pairs = [(rec.user_id, rec.project_id) for rec in self]
        res = super().unlink()
        for user, project in context_pairs:
            self._deprovision(user, project)
        return res

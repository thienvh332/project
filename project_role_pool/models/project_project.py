from odoo import api, fields, models

_PPM_READONLY_EXPR = "id and not ppm_can_write"


class ProjectProject(models.Model):
    _inherit = "project.project"

    ppm_pool_member_ids = fields.One2many(
        "project.role.pool.member",
        "project_id",
        string="Role Pool Members",
    )
    ppm_can_manage_members = fields.Boolean(
        compute="_compute_ppm_can_manage_members",
        string="Can Manage Pool Members",
    )
    ppm_can_write = fields.Boolean(
        compute="_compute_ppm_can_write",
        string="Can Write (PPM)",
    )

    @api.depends_context("uid")
    def _compute_ppm_can_write(self):
        is_god = (
            self.env.user.has_group("base.group_system")
            or self.env.user.has_group("project.group_project_manager")
        )
        if is_god:
            for rec in self:
                rec.ppm_can_write = True
            return

        member_env = self.env["project.role.pool.member"]
        for rec in self:
            if not rec.id:
                rec.ppm_can_write = False
                continue
            members = member_env.sudo().search([
                ("user_id", "=", self.env.uid),
                ("project_id", "=", rec.id)
            ])
            rec.ppm_can_write = any(m.can_write_project for m in members)

    @api.depends_context("uid")
    def _compute_ppm_can_manage_members(self):
        member_env = self.env["project.role.pool.member"]
        is_god = (
            self.env.user.has_group("base.group_system")
            or self.env.user.has_group("project.group_project_manager")
        )
        if is_god:
            for rec in self:
                rec.ppm_can_manage_members = True
            return

        allowed_ids = set(
            member_env.sudo().search([
                ("user_id", "=", self.env.uid),
                ("project_id", "in", self.ids),
                ("pool_id.hierarchy_level", "<=", 3),
            ]).mapped("project_id").ids
        )
        for rec in self:
            rec.ppm_can_manage_members = rec.id in allowed_ids

    def _ppm_should_restrict_view(self):
        u = self.env.user
        return (
            u.has_group("project_role_pool.group_ppm_base")
            and not u.has_group("base.group_system")
            and not u.has_group("project.group_project_manager")
        )

    @api.model_create_multi
    def create(self, vals_list):
        projects = super().create(vals_list)
        projects._auto_add_master_admin_members()
        return projects

    def _auto_add_master_admin_members(self):
        """Auto-add all master admin pool members to each newly created project."""
        master_pools = self.env["project.role.pool"].sudo().search([
            ("is_ppm_master_admin", "=", True)
        ])
        if not master_pools:
            return
        existing_members = self.env["project.role.pool.member"].sudo().search([
            ("pool_id", "in", master_pools.ids),
        ])
        if not existing_members:
            return
        seen = set()
        to_create = []
        for project in self:
            for m in existing_members:
                key = (m.pool_id.id, m.user_id.id, project.id)
                if key not in seen:
                    seen.add(key)
                    to_create.append({
                        "pool_id": m.pool_id.id,
                        "user_id": m.user_id.id,
                        "project_id": project.id,
                        "added_by": self.env.uid,
                    })
        if to_create:
            self.env["project.role.pool.member"].with_context(
                ppm_no_checks=True
            ).create(to_create)

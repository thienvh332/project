from odoo import api, fields, models
from odoo.exceptions import UserError


class ProjectRolePool(models.Model):
    _name = "project.role.pool"
    _description = "Project Role Pool"
    _order = "hierarchy_level, name"

    name = fields.Char(required=True)
    hierarchy_level = fields.Integer(
        string="Hierarchy Level",
        required=True,
        default=2,
        help="Lower number = higher authority. Level 1 = PPM Master Admin.",
    )
    capability_group_ids = fields.Many2many(
        "res.groups",
        "project_role_pool_group_rel",
        "pool_id",
        "group_id",
        string="Capability Groups",
        help=(
            "Odoo groups assigned globally to pool members. "
            "Their ir.model.access entries determine model-level permissions. "
            "Per-project write restriction is enforced via ir.rules using "
            "can_write_project / can_write_task on pool.member records."
        ),
    )
    description = fields.Text()
    is_ppm_master_admin = fields.Boolean(
        string="PPM Master Admin Pool",
        default=False,
        copy=False,
        help=(
            "Members are automatically added to all projects and cannot be "
            "removed as the last active member."
        ),
    )
    member_ids = fields.One2many("project.role.pool.member", "pool_id", string="Members")
    member_count = fields.Integer(compute="_compute_member_count", string="Members")

    @api.depends("member_ids")
    def _compute_member_count(self):
        for pool in self:
            pool.member_count = len(pool.member_ids)

    def write(self, vals):
        if "is_ppm_master_admin" not in vals:
            self._check_can_modify()
        res = super().write(vals)
        if "capability_group_ids" in vals:
            self.env.registry.clear_cache()
            for user in self.mapped("member_ids.user_id"):
                user._sync_ppm_groups()
        return res

    def unlink(self):
        for pool in self:
            if pool.is_ppm_master_admin:
                raise UserError(self.env._("The PPM Master Admin pool cannot be deleted."))
        self._check_can_modify()
        return super().unlink()

    def _check_can_modify(self):
        master_pools = self.filtered("is_ppm_master_admin")
        if not master_pools:
            return
        if not self.env.user._is_ppm_master_admin():
            raise UserError(
                self.env._("Only PPM Master Admin members can modify the PPM Master Admin pool.")
            )

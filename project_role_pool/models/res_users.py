from odoo import fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    ppm_pool_member_ids = fields.One2many(
        "project.role.pool.member",
        "user_id",
        string="PPM Pool Memberships",
    )

    def _is_ppm_master_admin(self):
        self.ensure_one()
        if self.has_group("base.group_system"):
            return True
        master_pools = self.env["project.role.pool"].sudo().search([
            ("is_ppm_master_admin", "=", True)
        ])
        if not master_pools:
            return False
        return bool(self.env["project.role.pool.member"].sudo().search([
            ("user_id", "=", self.id),
            ("pool_id", "in", master_pools.ids),
        ], limit=1))

    def _sync_ppm_groups(self):
        """Grant or revoke group_ppm_base and capability groups based on pool memberships.
        
        We assign capability groups globally so that users have model-level access rights.
        Per-project restrictions are enforced via ir.rules using can_write_project / can_write_task.
        """
        self.ensure_one()
        base_group = self.env.ref(
            "project_role_pool.group_ppm_base", raise_if_not_found=False
        )
        if not base_group:
            return
            
        all_pools = self.env["project.role.pool"].sudo().search([])
        all_capability_groups = all_pools.mapped("capability_group_ids")
        
        desired_groups = set()
        has_any = bool(self.sudo().ppm_pool_member_ids)
        if has_any:
            desired_groups.add(base_group.id)
            for member in self.sudo().ppm_pool_member_ids:
                desired_groups.update(member.pool_id.capability_group_ids.ids)
                
        current_groups = set(self.sudo().group_ids.ids)
        
        # We only manage the base_group and any capability groups used by pools
        managed_groups = set(all_capability_groups.ids) | {base_group.id}
        
        groups_to_add = desired_groups - current_groups
        groups_to_remove = (managed_groups & current_groups) - desired_groups
        
        commands = []
        for gid in groups_to_add:
            commands.append((4, gid))
        for gid in groups_to_remove:
            commands.append((3, gid))
            
        if commands:
            self.sudo().write({"group_ids": commands})

    # Keep old name as alias so existing call sites don't break during transition
    def _sync_ppm_base_group(self):
        self._sync_ppm_groups()

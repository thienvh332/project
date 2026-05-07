from odoo import fields, models


class ProjectTask(models.Model):
    _inherit = "project.task"

    ppm_can_write = fields.Boolean(
        related="project_id.ppm_can_write",
        string="Can Write (PPM)",
    )

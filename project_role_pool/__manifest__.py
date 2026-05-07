{
    "name": "Project PPM Role Pools",
    "summary": "Hierarchical role-based access control for projects",
    "version": "19.0.1.0.0",
    "category": "Project",
    "author": "Trobz",
    "license": "LGPL-3",
    "depends": ["project"],
    "data": [
        "security/ppm_security.xml",
        "security/ir.model.access.csv",
        "data/data.xml",
        "views/project_role_pool_views.xml",
        "views/project_project_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "project_role_pool/static/src/js/form_controller.js",
        ],
    },
    "installable": True,
    "auto_install": False,
}

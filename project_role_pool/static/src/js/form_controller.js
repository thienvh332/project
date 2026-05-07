/** @odoo-module **/

import { useEffect } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";

const PPM_MODELS = new Set(["project.project", "project.task"]);

/**
 * When a PPM user opens an existing project or task they cannot write to,
 * switch the record to readonly mode so the entire form reflects the
 * restriction — not just individual field attributes.
 *
 * ppm_can_write is injected into the arch by ProjectProject._get_view /
 * ProjectTask._get_view (Python side) so the field value is always loaded.
 */
patch(FormController.prototype, {
    setup() {
        super.setup();

        useEffect(
            () => {
                const record = this.model.root;
                if (
                    record?.resId &&
                    PPM_MODELS.has(this.props.resModel) &&
                    "ppm_can_write" in (record.data || {}) &&
                    record.data.ppm_can_write === false &&
                    record.isInEdition
                ) {
                    // switchMode goes through the model mutex — fire-and-forget.
                    record.switchMode("readonly");
                }
            },
            () => [
                this.model.root?.data?.ppm_can_write,
                this.model.root?.resId,
            ]
        );
    },
});

/** @odoo-module **/

import { proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { session } from "@web/session";

export const lcUiService = {
    start() {
        const config = session.lc_flow_ui || {};
        const state = proxy({
            menuLayout: config.menu_layout || "left_drawer",
            chatterDefaultHidden:
                config.chatter_default_hidden !== undefined
                    ? Boolean(config.chatter_default_hidden)
                    : true,
            get isLeftDrawer() {
                return this.menuLayout === "left_drawer";
            },
        });
        return state;
    },
};

registry.category("services").add("lc_ui", lcUiService);

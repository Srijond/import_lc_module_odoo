/** @odoo-module **/

import { Component, onWillUnmount, proxy, useEffect } from "@odoo/owl";
import { router, routerBus } from "@web/core/browser/router";
import { useBus, useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { WebClient } from "@web/webclient/webclient";

export class LcLeftDrawer extends Component {
    static template = "lc_flow.LeftDrawer";

    setup() {
        this.menuService = useService("menu");
        this.ui = useService("ui");
        this.lcUi = useService("lc_ui");

        this.state = proxy({
            collapsed: false,
            closedGroups: {},
            activeMenuId: Number(router.current.menu_id || 0),
        });

        const refresh = () => {
            this.state.activeMenuId = Number(router.current.menu_id || 0);
        };
        useBus(this.env.bus, "MENUS:APP-CHANGED", refresh);
        useBus(routerBus, "ROUTE_CHANGE", refresh);

        // Toggle body class reactively so top navbar sections hide cleanly in left_drawer mode
        useEffect(() => {
            document.body.classList.toggle("o_lc_left_drawer_mode", this.isVisible);
        });
        onWillUnmount(() => {
            document.body.classList.remove("o_lc_left_drawer_mode");
        });
    }

    get currentApp() {
        return this.menuService.getCurrentApp();
    }

    get sections() {
        const app = this.currentApp;
        if (!app) {
            return [];
        }
        return this.menuService.getMenuAsTree(app.id)?.childrenTree || [];
    }

    get isVisible() {
        return this.lcUi.isLeftDrawer && !this.ui.isSmall && this.sections.length > 0;
    }

    toggleCollapse() {
        this.state.collapsed = !this.state.collapsed;
    }

    toggleGroup(sectionId) {
        this.state.closedGroups[sectionId] = !this.state.closedGroups[sectionId];
    }

    isGroupOpen(sectionId) {
        return !this.state.closedGroups[sectionId];
    }

    onSelectMenu(menu) {
        if (menu.actionID) {
            this.state.activeMenuId = menu.id;
            this.menuService.selectMenu(menu);
        }
    }

    isMenuActive(menu) {
        if (menu.id === this.state.activeMenuId) {
            return true;
        }
        return (menu.childrenTree || []).some((child) => this.isMenuActive(child));
    }
}

patch(WebClient, {
    components: {
        ...WebClient.components,
        LcLeftDrawer,
    },
});

patch(WebClient.prototype, {
    setup() {
        super.setup(...arguments);
        this.lcUi = useService("lc_ui");
        this.ui = useService("ui");
    },

    get lcShowLeftDrawer() {
        return Boolean(
            this.lcUi?.isLeftDrawer &&
                !this.state.fullscreen &&
                !this.ui?.isSmall
        );
    },
});

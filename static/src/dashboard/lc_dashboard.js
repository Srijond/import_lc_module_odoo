/** @odoo-module **/

import { Component, onWillStart, proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class LcDashboard extends Component {
    static template = "lc_flow.Dashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({
            loading: true,
            data: null,
        });

        onWillStart(async () => {
            await this.loadData();
        });
    }

    async loadData() {
        this.state.loading = true;
        try {
            this.state.data = await this.orm.call("lc.dashboard", "get_dashboard_data", []);
        } finally {
            this.state.loading = false;
        }
    }

    formatMoney(amount, symbol = null) {
        const sym = symbol !== null ? symbol : this.state.data?.currency_symbol || "৳";
        const val = Number(amount || 0);
        return `${sym} ${val.toLocaleString(undefined, {
            minimumFractionDigits: 0,
            maximumFractionDigits: 0,
        })}`;
    }

    openList(model, name, domain = []) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: model,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain,
        });
    }

    openRecord(model, resId) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: resId,
            views: [[false, "form"]],
        });
    }

    createRecord(model, name) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: model,
            views: [[false, "form"]],
            target: "current",
        });
    }

    getExpiryBadgeClass(tone) {
        if (tone === "expired" || tone === "urgent") {
            return "text-bg-danger";
        }
        if (tone === "warning") {
            return "text-bg-warning";
        }
        return "text-bg-light text-muted border";
    }

    getStateBadgeClass(state) {
        if (["received", "fully_shipped", "released", "delivered", "verified"].includes(state)) {
            return "text-bg-success";
        }
        if (["opened", "partial_shipped", "in_transit", "arrived", "cleared", "duty_paid"].includes(state)) {
            return "text-bg-info";
        }
        if (["submitted", "booked", "be_submitted", "assessed"].includes(state)) {
            return "text-bg-warning";
        }
        if (["cancelled", "rejected"].includes(state)) {
            return "text-bg-danger";
        }
        return "text-bg-secondary";
    }
}

registry.category("actions").add("lc_flow.dashboard", LcDashboard);

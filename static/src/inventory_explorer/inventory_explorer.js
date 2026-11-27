/** @odoo-module **/

import { Component, onWillStart, proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class LcInventoryExplorer extends Component {
    static template = "lc_flow.InventoryExplorer";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        this.state = proxy({
            loadingLeft: false,
            loadingRight: false,
            currencySymbol: "৳",
            warehouses: [],
            categories: [],
            locations: [],
            selectedLocation: null,
            stockRows: [],
            totalQty: 0,
            totalCost: 0,
            leftFilters: {
                name: "",
                usage: "all",
                warehouse_id: "",
            },
            rightFilters: {
                category_id: "",
                search: "",
            },
        });

        onWillStart(async () => {
            await this.initExplorer();
        });
    }

    async initExplorer() {
        this.state.loadingLeft = true;
        try {
            const res = await this.orm.call("lc.inventory.explorer", "get_explorer_init_data", [
                this.state.leftFilters,
            ]);
            this.state.currencySymbol = res.currency_symbol || "৳";
            this.state.warehouses = res.warehouses || [];
            this.state.categories = res.categories || [];
            this.state.locations = res.locations || [];

            if (this.state.locations.length && !this.state.selectedLocation) {
                await this.selectLocation(this.state.locations[0]);
            }
        } finally {
            this.state.loadingLeft = false;
        }
    }

    async searchLocations() {
        this.state.loadingLeft = true;
        try {
            this.state.locations = await this.orm.call(
                "lc.inventory.explorer",
                "get_inventory_locations",
                [this.state.leftFilters]
            );
            if (this.state.locations.length) {
                const stillExists = this.state.locations.find(
                    (l) => l.id === this.state.selectedLocation?.id
                );
                await this.selectLocation(stillExists || this.state.locations[0]);
            } else {
                this.state.selectedLocation = null;
                this.state.stockRows = [];
                this.state.totalQty = 0;
                this.state.totalCost = 0;
            }
        } finally {
            this.state.loadingLeft = false;
        }
    }

    async selectLocation(loc) {
        this.state.selectedLocation = loc;
        await this.searchStock();
    }

    async searchStock() {
        if (!this.state.selectedLocation) {
            return;
        }
        this.state.loadingRight = true;
        try {
            const res = await this.orm.call("lc.inventory.explorer", "get_location_stock", [
                this.state.selectedLocation.id,
                this.state.rightFilters,
            ]);
            this.state.stockRows = res.rows || [];
            this.state.totalQty = res.total_qty || 0;
            this.state.totalCost = res.total_cost || 0;
        } finally {
            this.state.loadingRight = false;
        }
    }

    async resetRightFilters() {
        this.state.rightFilters.category_id = "";
        this.state.rightFilters.search = "";
        await this.searchStock();
    }

    createLocation() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "New Stock Location",
            res_model: "stock.location",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openProduct(productId) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "product.product",
            res_id: productId,
            views: [[false, "form"]],
        });
    }

    openProductLedger() {
        if (!this.state.selectedLocation) {
            return;
        }
        const locId = this.state.selectedLocation.id;
        this.action.doAction({
            type: "ir.actions.act_window",
            name: `Product Ledger: ${this.state.selectedLocation.complete_name}`,
            res_model: "stock.move.line",
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: ["|", ["location_id", "=", locId], ["location_dest_id", "=", locId]],
        });
    }

    formatNumber(val) {
        return Number(val || 0).toLocaleString(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        });
    }

    formatMoney(val) {
        return `${this.state.currencySymbol} ${this.formatNumber(val)}`;
    }
}

registry.category("actions").add("lc_flow.inventory_explorer", LcInventoryExplorer);

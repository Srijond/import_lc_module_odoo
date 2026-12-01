/** @odoo-module **/

import { Component, onWillStart, proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useChart } from "@web/core/utils/chart_hook";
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

        this.waterfallChart = useChart(() => this.getWaterfallChartConfig());
        this.bankChart = useChart(() => this.getBankExposureChartConfig());
        this.trendChart = useChart(() => this.getMonthlyTrendChartConfig());
        this.customsChart = useChart(() => this.getCustomsSplitChartConfig());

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

    formatCompactMoney(val) {
        const sym = this.state.data?.currency_symbol || "৳";
        const num = Number(val || 0);
        const abs = Math.abs(num);
        if (abs >= 1_000_000) {
            return `${sym} ${(num / 1_000_000).toFixed(2)}M`;
        }
        if (abs >= 1_000) {
            return `${sym} ${(num / 1_000).toFixed(0)}K`;
        }
        return `${sym} ${num.toFixed(0)}`;
    }

    getWaterfallChartConfig() {
        const wf = this.state.data?.charts?.waterfall || {
            labels: [],
            ranges: [],
            deltas: [],
            colors: [],
        };
        return {
            type: "bar",
            data: {
                labels: wf.labels,
                datasets: [
                    {
                        label: "Cost Step (BDT)",
                        data: wf.ranges,
                        backgroundColor: wf.colors,
                        borderRadius: 6,
                        borderSkipped: false,
                        barPercentage: 0.62,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const delta = wf.deltas[ctx.dataIndex] ?? 0;
                                const prefix =
                                    ctx.dataIndex === 0 || ctx.dataIndex === wf.labels.length - 1
                                        ? ""
                                        : delta >= 0
                                        ? "+"
                                        : "";
                                return `${ctx.label}: ${prefix}${this.formatMoney(delta)}`;
                            },
                        },
                    },
                },
                scales: {
                    x: { grid: { display: false } },
                    y: {
                        beginAtZero: true,
                        ticks: { callback: (val) => this.formatCompactMoney(val) },
                    },
                },
            },
        };
    }

    getBankExposureChartConfig() {
        const be = this.state.data?.charts?.bank_exposure || {
            bank_ids: [],
            labels: [],
            lc_volume: [],
            margin_locked: [],
            ltr_loan: [],
        };
        return {
            type: "bar",
            data: {
                labels: be.labels,
                datasets: [
                    {
                        label: "LC Volume",
                        data: be.lc_volume,
                        backgroundColor: "#0F4C81",
                        borderRadius: 5,
                    },
                    {
                        label: "Margin Locked",
                        data: be.margin_locked,
                        backgroundColor: "#0D9488",
                        borderRadius: 5,
                    },
                    {
                        label: "LTR / UPAS Loan",
                        data: be.ltr_loan,
                        backgroundColor: "#F59E0B",
                        borderRadius: 5,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                onClick: (_ev, elements) => {
                    if (!elements?.length) {
                        return;
                    }
                    const idx = elements[0].index;
                    const bankId = be.bank_ids[idx];
                    const domain = bankId
                        ? [["issuing_bank_id", "=", bankId], ["state", "!=", "cancelled"]]
                        : [["issuing_bank_id", "=", false], ["state", "!=", "cancelled"]];
                    this.openList("lc.application", `LCs — ${be.labels[idx]}`, domain);
                },
                plugins: {
                    legend: { position: "bottom" },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.dataset.label}: ${this.formatMoney(ctx.raw)}`,
                        },
                    },
                },
                scales: {
                    x: { grid: { display: false } },
                    y: {
                        beginAtZero: true,
                        ticks: { callback: (val) => this.formatCompactMoney(val) },
                    },
                },
            },
        };
    }

    getMonthlyTrendChartConfig() {
        const mt = this.state.data?.charts?.monthly_trend || {
            labels: [],
            lc_volume: [],
            landed_shipments: [],
        };
        return {
            type: "bar",
            data: {
                labels: mt.labels,
                datasets: [
                    {
                        type: "bar",
                        label: "LC Opened Value",
                        data: mt.lc_volume,
                        backgroundColor: "rgba(15, 76, 129, 0.82)",
                        borderRadius: 5,
                        order: 2,
                    },
                    {
                        type: "line",
                        label: "Landed Shipments Value",
                        data: mt.landed_shipments,
                        borderColor: "#0D9488",
                        backgroundColor: "rgba(13, 148, 136, 0.15)",
                        borderWidth: 2.5,
                        pointRadius: 4,
                        pointBackgroundColor: "#0D9488",
                        tension: 0.3,
                        fill: true,
                        order: 1,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: "bottom" },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.dataset.label}: ${this.formatMoney(ctx.raw)}`,
                        },
                    },
                },
                scales: {
                    x: { grid: { display: false } },
                    y: {
                        beginAtZero: true,
                        ticks: { callback: (val) => this.formatCompactMoney(val) },
                    },
                },
            },
        };
    }

    getCustomsSplitChartConfig() {
        const cs = this.state.data?.charts?.customs_split || {
            labels: [],
            values: [],
        };
        return {
            type: "doughnut",
            data: {
                labels: cs.labels,
                datasets: [
                    {
                        data: cs.values,
                        backgroundColor: ["#DC2626", "#0D9488", "#2563EB"],
                        borderWidth: 2,
                        borderColor: "#ffffff",
                        hoverOffset: 6,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "62%",
                onClick: () => {
                    this.openList("lc.customs.clearance", "Customs Clearances", [
                        ["state", "!=", "cancelled"],
                    ]);
                },
                plugins: {
                    legend: { position: "bottom" },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.label}: ${this.formatMoney(ctx.raw)}`,
                        },
                    },
                },
            },
        };
    }
}

registry.category("actions").add("lc_flow.dashboard", LcDashboard);

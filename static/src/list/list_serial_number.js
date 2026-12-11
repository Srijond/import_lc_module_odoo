/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";

patch(ListRenderer.prototype, {
    /**
     * Centrally show a 1-based serial number (#) as the first data column
     * on all list views and inline x2many grids.
     */
    get hasSerialColumn() {
        return !this.props.list?.context?.no_serial_number;
    },

    get nbCols() {
        return super.nbCols + (this.hasSerialColumn ? 1 : 0);
    },

    getGroupNameCellColSpan(group) {
        return super.getGroupNameCellColSpan(group) + (this.hasSerialColumn ? 1 : 0);
    },

    /**
     * Compute 1-based row serial number respecting list pagination offset.
     */
    getRowSerialNumber(recordIndex, list) {
        const offset = list?.offset || 0;
        return offset + (recordIndex || 0) + 1;
    },
});

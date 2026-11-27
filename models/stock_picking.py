from odoo import _, api, fields, models


class StockPicking(models.Model):
    """Extend stock.picking to integrate directly with Import Shipments and track received quantities."""

    _inherit = 'stock.picking'

    lc_id = fields.Many2one(
        'lc.application',
        string='Letter of Credit',
        compute='_compute_lc_shipment_links',
        store=True,
        readonly=False,
        index=True,
    )
    lc_shipment_id = fields.Many2one(
        'lc.shipment',
        string='Import Shipment',
        index=True,
        tracking=True,
        domain="[('purchase_order_id', '=', purchase_id)]",
    )

    @api.depends('purchase_id', 'purchase_id.lc_ids', 'lc_shipment_id')
    def _compute_lc_shipment_links(self):
        for picking in self:
            if picking.lc_shipment_id:
                picking.lc_id = picking.lc_shipment_id.lc_id
            elif picking.purchase_id and picking.purchase_id.lc_ids:
                picking.lc_id = picking.purchase_id.lc_ids[:1]
            elif not picking.lc_id:
                picking.lc_id = False

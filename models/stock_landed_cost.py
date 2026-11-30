from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class StockLandedCost(models.Model):
    """Extend stock.landed.cost to link directly to Import LC and Shipment."""

    _inherit = 'stock.landed.cost'

    lc_id = fields.Many2one(
        'lc.application',
        string='Letter of Credit',
        index=True,
        tracking=True,
    )
    lc_shipment_id = fields.Many2one(
        'lc.shipment',
        string='Import Shipment',
        index=True,
        tracking=True,
        domain="[('lc_id', '=?', lc_id)]",
    )
    customs_clearance_id = fields.Many2one(
        'lc.customs.clearance',
        string='Customs Clearance (B/E)',
        index=True,
        tracking=True,
    )

    @api.onchange('lc_shipment_id')
    def _onchange_lc_shipment_id(self):
        for rec in self:
            if rec.lc_shipment_id:
                rec.lc_id = rec.lc_shipment_id.lc_id
                # Automatically pre-fill incoming pickings for this shipment
                incoming_pickings = rec.lc_shipment_id.picking_ids.filtered(
                    lambda p: p.state == 'done'
                    and p.picking_type_code == 'incoming'
                    and not p.return_ids.filtered(lambda r: r.state == 'done')
                )
                if incoming_pickings:
                    rec.picking_ids = [Command.set(incoming_pickings.ids)]
                elif rec.lc_shipment_id.purchase_order_id:
                    po_pickings = rec.lc_shipment_id.purchase_order_id.picking_ids.filtered(
                        lambda p: p.state == 'done'
                        and p.picking_type_code == 'incoming'
                        and not p.return_ids.filtered(lambda r: r.state == 'done')
                    )
                    if po_pickings:
                        rec.picking_ids = [Command.set(po_pickings.ids)]


class StockLandedCostLine(models.Model):
    _inherit = 'stock.landed.cost.lines'

    @api.onchange('product_id')
    def onchange_product_id(self):
        res = super().onchange_product_id()
        for line in self:
            company = line.cost_id.company_id or self.env.company
            if line.product_id and company.lc_clearing_account_id and (line.cost_id.lc_id or line.cost_id.lc_shipment_id):
                line.account_id = company.lc_clearing_account_id
        return res

from odoo import Command, _, api, fields, models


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
        domain="[('state', '!=', 'cancelled')]",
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

    @api.onchange('lc_shipment_id')
    def _onchange_lc_shipment_id(self):
        """Auto-fill LC, Vendor, Origin, and Shipment product lines when selecting a Shipment on a draft Receipt."""
        for picking in self:
            shipment = picking.lc_shipment_id
            if not shipment:
                continue
            picking.lc_id = shipment.lc_id
            if not picking.partner_id and shipment.partner_id:
                picking.partner_id = shipment.partner_id
            if not picking.origin:
                picking.origin = shipment.name

            if picking.state != 'draft' or picking.move_ids or not shipment.line_ids:
                continue

            src_loc = picking.location_id or picking.picking_type_id.default_location_src_id
            dest_loc = picking.location_dest_id or picking.picking_type_id.default_location_dest_id
            if not (src_loc and dest_loc):
                continue

            move_cmds = []
            for line in shipment.line_ids:
                if not line.product_id or line.product_id.type == 'service':
                    continue
                qty = max((line.product_qty or 0.0) - (line.received_qty or 0.0), 0.0) or (line.product_qty or 0.0)
                if qty <= 0:
                    continue
                move_cmds.append(Command.create({
                    'product_id': line.product_id.id,
                    'description_picking': line.name or line.product_id.display_name,
                    'product_uom_qty': qty,
                    'uom_id': line.uom_id.id or line.product_id.uom_id.id,
                    'location_id': src_loc.id,
                    'location_dest_id': dest_loc.id,
                    'picking_type_id': picking.picking_type_id.id,
                    'company_id': picking.company_id.id or shipment.company_id.id,
                }))
            if move_cmds:
                picking.move_ids = move_cmds


class StockMove(models.Model):
    """Value incoming LC Shipment receipts from shipment line prices when no PO line exists."""

    _inherit = 'stock.move'

    def _get_value_from_quotation(self, quantity):
        res = super()._get_value_from_quotation(quantity)
        if res.get('quantity') or self.purchase_line_id:
            return res
        shipment = self.picking_id.lc_shipment_id
        if not shipment or self.picking_type_id.code != 'incoming':
            return res

        shp_lines = shipment.line_ids.filtered(lambda l: l.product_id == self.product_id)
        if not shp_lines:
            return res

        total_qty = sum(shp_lines.mapped('product_qty'))
        if total_qty <= 0:
            return res

        total_fcy = sum((l.product_qty or 0.0) * (l.price_unit or 0.0) for l in shp_lines)
        avg_price_fcy = total_fcy / total_qty
        line_uom = shp_lines[0].uom_id
        if line_uom and self.product_id.uom_id and line_uom != self.product_id.uom_id:
            avg_price_fcy = line_uom._compute_price(avg_price_fcy, self.product_id.uom_id)

        company = self.company_id or shipment.company_id or self.env.company
        company_currency = company.currency_id
        shp_currency = shipment.currency_id or company_currency
        conv_date = shipment.shipment_date or self.date or fields.Date.context_today(self)
        if shp_currency != company_currency:
            price_unit_bdt = shp_currency._convert(
                avg_price_fcy, company_currency, company, conv_date, round=False
            )
        else:
            price_unit_bdt = avg_price_fcy

        if price_unit_bdt <= 0:
            return res

        value = price_unit_bdt * quantity
        return {
            'value': value,
            'quantity': quantity,
            'description': _(
                '%(value)s for %(quantity)s %(unit)s from Import Shipment %(shipment)s',
                value=company_currency.format(value),
                quantity=quantity,
                unit=self.product_id.uom_id.name,
                shipment=shipment.display_name,
            ),
        }

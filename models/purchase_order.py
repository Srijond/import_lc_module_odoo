from odoo import _, api, fields, models


class PurchaseOrder(models.Model):
    """Extend standard Purchase Order with Import Indent, PI, LC, and Shipment links."""

    _inherit = 'purchase.order'

    lc_indent_id = fields.Many2one(
        'lc.indent',
        string='Import Indent',
        copy=False,
        ondelete='set null',
    )
    lc_pi_id = fields.Many2one(
        'lc.proforma.invoice',
        string='Proforma Invoice',
        copy=False,
        ondelete='set null',
    )
    lc_ids = fields.Many2many(
        'lc.application',
        'lc_application_purchase_rel',
        'purchase_id',
        'lc_id',
        string='Letters of Credit',
        copy=False,
    )
    lc_count = fields.Integer(string='LC Count', compute='_compute_lc_links_count')
    lc_shipment_ids = fields.One2many(
        'lc.shipment',
        'purchase_order_id',
        string='Import Shipments',
    )
    lc_shipment_count = fields.Integer(string='Shipment Count', compute='_compute_lc_links_count')

    @api.depends('lc_ids', 'lc_shipment_ids')
    def _compute_lc_links_count(self):
        for order in self:
            order.lc_count = len(order.lc_ids)
            order.lc_shipment_count = len(order.lc_shipment_ids.filtered(lambda s: s.state != 'cancelled'))

    def action_view_lc_applications(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Letters of Credit'),
            'res_model': 'lc.application',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.lc_ids.ids)],
        }

    def action_view_lc_shipments(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import Shipments'),
            'res_model': 'lc.shipment',
            'view_mode': 'list,form',
            'domain': [('purchase_order_id', '=', self.id)],
            'context': {'default_purchase_order_id': self.id},
        }

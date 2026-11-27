from odoo import api, fields, models


class AccountMove(models.Model):
    """Extend account.move to link Vendor Bills and Journal Entries to LC and Shipment."""

    _inherit = 'account.move'

    lc_id = fields.Many2one(
        'lc.application',
        string='Letter of Credit',
        index=True,
        tracking=True,
        compute='_compute_lc_links',
        store=True,
        readonly=False,
    )
    lc_shipment_id = fields.Many2one(
        'lc.shipment',
        string='Import Shipment',
        index=True,
        tracking=True,
        domain="[('lc_id', '=?', lc_id)]",
    )
    import_cost_type = fields.Selection(
        [
            ('supplier', 'Foreign Supplier Commercial Invoice'),
            ('freight', 'Sea / Air Freight Charge'),
            ('insurance', 'Marine Insurance Premium'),
            ('cnf', 'C&F Agent Bill & Commission'),
            ('duty', 'Customs Duty / Port Fees'),
            ('bank', 'Bank Charges & Commission'),
            ('other', 'Other Acquisition Expense'),
        ],
        string='Import Cost Category',
        tracking=True,
        help='Classifies this bill for LC Landed Cost calculation and financial summary.',
    )

    @api.depends('invoice_line_ids.purchase_order_id', 'lc_shipment_id')
    def _compute_lc_links(self):
        for move in self:
            if move.lc_shipment_id and move.lc_shipment_id.lc_id:
                move.lc_id = move.lc_shipment_id.lc_id
            elif not move.lc_id:
                # Find from linked purchase orders
                pos = move.invoice_line_ids.purchase_order_id
                if pos and pos.lc_ids:
                    move.lc_id = pos.lc_ids[:1]


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    lc_cost_type = fields.Selection(
        related='move_id.import_cost_type',
        string='Import Cost Category',
        readonly=True,
    )

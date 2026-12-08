from odoo import Command, _, api, fields, models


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

    @api.onchange('import_cost_type', 'lc_shipment_id')
    def _onchange_supplier_shipment_lines(self):
        """Auto-fill Foreign Supplier, Currency, Ref, and Shipment product lines for supplier import bills."""
        for move in self:
            if (
                move.move_type != 'in_invoice'
                or move.state != 'draft'
                or move.import_cost_type != 'supplier'
                or not move.lc_shipment_id
            ):
                continue
            shipment = move.lc_shipment_id
            if shipment.lc_id:
                move.lc_id = shipment.lc_id
            if shipment.partner_id:
                move.partner_id = shipment.partner_id
            if shipment.currency_id:
                move.currency_id = shipment.currency_id
            if not move.ref:
                move.ref = shipment.bl_awb_number or shipment.name

            if move.invoice_line_ids or not shipment.line_ids:
                continue

            line_cmds = []
            for line in shipment.line_ids:
                if not line.product_id:
                    continue
                line_cmds.append(Command.create({
                    'product_id': line.product_id.id,
                    'name': line.name or line.product_id.display_name,
                    'quantity': line.product_qty or 1.0,
                    'product_uom_id': line.uom_id.id or line.product_id.uom_id.id,
                    'price_unit': line.price_unit or 0.0,
                    'tax_ids': [Command.clear()],
                }))
            if line_cmds:
                move.invoice_line_ids = line_cmds

    def button_create_landed_costs(self):
        """Preserve the Vendor Bill line's account_id (e.g. LC Clearing Account) and link LC/Shipment."""
        action = super().button_create_landed_costs()
        landed_cost_id = action.get('res_id')
        if landed_cost_id and (self.lc_id or self.lc_shipment_id):
            landed_cost = self.env['stock.landed.cost'].browse(landed_cost_id)
            bill_lines = self.line_ids.filtered(lambda line: line.is_landed_costs_line)
            for lc_line, bill_line in zip(landed_cost.cost_lines, bill_lines):
                if bill_line.account_id:
                    lc_line.account_id = bill_line.account_id
            vals = {}
            if self.lc_id:
                vals['lc_id'] = self.lc_id.id
            if self.lc_shipment_id:
                vals['lc_shipment_id'] = self.lc_shipment_id.id
                if self.lc_shipment_id.customs_clearance_ids:
                    vals['customs_clearance_id'] = self.lc_shipment_id.customs_clearance_ids[:1].id
                active_pickings = self.lc_shipment_id.picking_ids.filtered(
                    lambda p: p.state == 'done'
                    and p.picking_type_code == 'incoming'
                    and not p.return_ids.filtered(lambda r: r.state == 'done')
                )
                if active_pickings:
                    vals['picking_ids'] = [(6, 0, active_pickings.ids)]
            if vals:
                landed_cost.write(vals)
        return action


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    lc_cost_type = fields.Selection(
        related='move_id.import_cost_type',
        string='Import Cost Category',
        readonly=True,
    )

    @api.onchange('product_id')
    def _onchange_product_lc_clearing_account(self):
        for line in self:
            move = line.move_id
            if (
                line.product_id
                and line.product_id.landed_cost_ok
                and move.move_type in ('in_invoice', 'in_refund')
                and (move.lc_id or move.lc_shipment_id)
                and move.company_id.lc_clearing_account_id
            ):
                line.account_id = move.company_id.lc_clearing_account_id


class AccountAccount(models.Model):
    _inherit = 'account.account'

    def action_view_lc_account_ledger(self):
        """Open posted Journal Items (Ledger) for this account."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Ledger: %s %s') % (self.code or '', self.name),
            'res_model': 'account.move.line',
            'view_mode': 'list,form',
            'domain': [('account_id', '=', self.id), ('parent_state', '=', 'posted')],
            'context': {'default_account_id': self.id},
        }

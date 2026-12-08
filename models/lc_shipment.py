from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_compare


class LcShipment(models.Model):
    """Import Shipment Tracking under an LC (supports partial shipments)."""

    _name = 'lc.shipment'
    _description = 'Import Shipment'
    _inherit = [
        'mail.thread',
        'mail.activity.mixin',
        'lc.sequence.mixin',
        'lc.state.guard.mixin',
    ]
    _order = 'shipment_date desc, id desc'

    _sequence_code = 'lc.shipment'

    lc_id = fields.Many2one(
        'lc.application',
        string='Letter of Credit',
        required=True,
        ondelete='restrict',
        index=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        'res.company',
        related='lc_id.company_id',
        store=True,
        readonly=True,
    )
    company_currency_id = fields.Many2one(
        'res.currency',
        related='lc_id.company_currency_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='lc_id.currency_id',
        store=True,
        readonly=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Supplier',
        related='lc_id.partner_id',
        store=True,
        readonly=True,
    )
    purchase_order_id = fields.Many2one(
        'purchase.order',
        string='Purchase Order',
        domain="[('lc_ids', 'in', lc_id)]",
        tracking=True,
    )

    transport_mode = fields.Selection(
        [
            ('sea', 'Sea Freight'),
            ('air', 'Air Freight'),
            ('land', 'Land Freight'),
        ],
        string='Transport Mode',
        required=True,
        default='sea',
        tracking=True,
    )
    bl_awb_number = fields.Char(string='BL / AWB Number', index='trigram', tracking=True)
    vessel_flight_name = fields.Char(string='Vessel / Flight Name', tracking=True)
    container_numbers = fields.Char(string='Container No(s)')
    pol_id = fields.Many2one('lc.port', string='Port of Loading', tracking=True)
    pod_id = fields.Many2one('lc.port', string='Port of Discharge', tracking=True)

    shipment_date = fields.Date(
        string='Shipment / BL Date',
        default=fields.Date.context_today,
        tracking=True,
    )
    etd = fields.Date(string='ETD (Estimated Departure)', tracking=True)
    eta = fields.Date(string='ETA (Estimated Arrival)', tracking=True)
    actual_arrival_date = fields.Date(string='Actual Arrival Date', tracking=True)

    line_ids = fields.One2many(
        'lc.shipment.line',
        'shipment_id',
        string='Shipment Lines',
        copy=True,
    )
    total_qty = fields.Float(
        string='Total Shipped Qty',
        compute='_compute_totals',
        store=True,
        digits='Product Unit',
    )
    amount_total = fields.Monetary(
        string='Shipment Value',
        compute='_compute_totals',
        store=True,
        currency_field='currency_id',
        tracking=True,
    )
    amount_total_company = fields.Monetary(
        string='Shipment Value (BDT)',
        compute='_compute_totals',
        store=True,
        currency_field='company_currency_id',
    )
    notes = fields.Text(string='Shipping Remarks')

    # Phase 2 Relationships: Customs Clearance, Documents & Warehouse Receipts
    customs_clearance_ids = fields.One2many(
        'lc.customs.clearance',
        'shipment_id',
        string='Customs Clearances',
    )
    customs_clearance_count = fields.Integer(
        string='Customs Clearances Count',
        compute='_compute_phase2_counts',
    )
    document_ids = fields.One2many(
        'lc.document',
        'shipment_id',
        string='Trade Documents',
    )
    document_count = fields.Integer(
        string='Document Count',
        compute='_compute_phase2_counts',
    )
    picking_ids = fields.One2many(
        'stock.picking',
        'lc_shipment_id',
        string='Warehouse Receipts',
    )
    picking_count = fields.Integer(
        string='Receipts Count',
        compute='_compute_phase2_counts',
    )

    # Discrepancy totals
    total_received_qty = fields.Float(
        string='Total Received Qty',
        compute='_compute_totals',
        store=True,
        digits='Product Unit',
    )
    total_damaged_qty = fields.Float(
        string='Total Damaged Qty',
        compute='_compute_totals',
        store=True,
        digits='Product Unit',
    )
    total_short_qty = fields.Float(
        string='Total Short Qty',
        compute='_compute_totals',
        store=True,
        digits='Product Unit',
    )

    # Phase 3 Relationships: Vendor Bills, Landed Costs, and Cost Sheet
    vendor_bill_ids = fields.One2many(
        'account.move',
        'lc_shipment_id',
        string='Vendor Bills',
        domain=[('move_type', '=', 'in_invoice')],
    )
    vendor_bill_count = fields.Integer(
        string='Vendor Bills Count',
        compute='_compute_phase3_counts',
    )
    landed_cost_ids = fields.One2many(
        'stock.landed.cost',
        'lc_shipment_id',
        string='Landed Costs',
    )
    landed_cost_count = fields.Integer(
        string='Landed Costs Count',
        compute='_compute_phase3_counts',
    )

    # Financial Cost Breakdown (Company Currency BDT)
    cost_freight = fields.Monetary(
        string='Freight Expense',
        compute='_compute_cost_breakdown',
        store=True,
        currency_field='company_currency_id',
    )
    cost_insurance = fields.Monetary(
        string='Insurance Premium',
        compute='_compute_cost_breakdown',
        store=True,
        currency_field='company_currency_id',
    )
    cost_cnf = fields.Monetary(
        string='C&F Service Charges',
        compute='_compute_cost_breakdown',
        store=True,
        currency_field='company_currency_id',
    )
    cost_customs_duty = fields.Monetary(
        string='Customs Duty & Charges',
        compute='_compute_cost_breakdown',
        store=True,
        currency_field='company_currency_id',
    )
    cost_other = fields.Monetary(
        string='Other Handling Costs',
        compute='_compute_cost_breakdown',
        store=True,
        currency_field='company_currency_id',
    )
    total_landed_cost_bdt = fields.Monetary(
        string='Total Landed Cost (BDT)',
        compute='_compute_cost_breakdown',
        store=True,
        currency_field='company_currency_id',
    )
    unit_landed_cost_bdt = fields.Monetary(
        string='Landed Cost Per Unit (BDT)',
        compute='_compute_cost_breakdown',
        store=True,
        currency_field='company_currency_id',
    )
    billed_acquisition_cost_bdt = fields.Monetary(
        string='Posted Acquisition Bills (BDT)',
        compute='_compute_clearing_reconciliation',
        currency_field='company_currency_id',
        help='Total posted non-supplier Vendor Bills (Freight, Insurance, C&F, Duty, Other) for this shipment.',
    )
    posted_landed_cost_bdt = fields.Monetary(
        string='Posted Landed Costs (BDT)',
        compute='_compute_clearing_reconciliation',
        currency_field='company_currency_id',
        help='Total validated Stock Landed Costs posted to Inventory for this shipment.',
    )
    clearing_variance_bdt = fields.Monetary(
        string='Unreconciled Clearing Balance (BDT)',
        compute='_compute_clearing_reconciliation',
        currency_field='company_currency_id',
        help='Difference between Posted Acquisition Bills and Validated Landed Costs (0 = fully reconciled).',
    )

    # Document Quantity & Unit Cost Mismatch Control (PI vs CI vs PL vs BL)
    has_mismatch = fields.Boolean(
        string='Document Mismatch Detected',
        compute='_compute_mismatch',
        store=True,
    )
    mismatch_summary = fields.Text(
        string='Mismatch Details',
        compute='_compute_mismatch',
        store=True,
    )
    mismatch_approved = fields.Boolean(
        string='Mismatch Approved',
        default=False,
        copy=False,
        tracking=True,
    )
    mismatch_approved_by = fields.Many2one(
        'res.users',
        string='Approved By',
        readonly=True,
        copy=False,
    )
    mismatch_note = fields.Text(
        string='Discrepancy / Mismatch Note',
        tracking=True,
        help='Explain the reason for CI / PL / BL quantity or unit cost variance.',
    )

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('booked', 'Booked'),
            ('in_transit', 'In Transit'),
            ('arrived', 'Arrived at Port'),
            ('cleared', 'Customs Cleared'),
            ('received', 'Goods Received'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        copy=False,
        tracking=True,
    )

    @api.depends('line_ids.product_qty', 'line_ids.price_subtotal', 'line_ids.received_qty', 'line_ids.damaged_qty', 'line_ids.short_qty', 'currency_id', 'company_currency_id', 'shipment_date')
    def _compute_totals(self):
        for rec in self:
            rec.total_qty = sum(rec.line_ids.mapped('product_qty'))
            shipped_val = sum(rec.line_ids.mapped('price_subtotal'))
            rec.amount_total = shipped_val
            rec.total_received_qty = sum(rec.line_ids.mapped('received_qty'))
            rec.total_damaged_qty = sum(rec.line_ids.mapped('damaged_qty'))
            rec.total_short_qty = sum(rec.line_ids.mapped('short_qty'))

            # Convert to company currency
            if rec.currency_id and rec.company_currency_id and rec.currency_id != rec.company_currency_id:
                rec.amount_total_company = rec.currency_id._convert(
                    shipped_val,
                    rec.company_currency_id,
                    rec.company_id,
                    rec.shipment_date or fields.Date.context_today(rec),
                )
            else:
                rec.amount_total_company = shipped_val

    @api.depends('customs_clearance_ids', 'document_ids', 'picking_ids')
    def _compute_phase2_counts(self):
        for rec in self:
            rec.customs_clearance_count = len(rec.customs_clearance_ids.filtered(lambda c: c.state != 'cancelled'))
            rec.document_count = len(rec.document_ids)
            rec.picking_count = len(rec.picking_ids)

    @api.depends('vendor_bill_ids', 'landed_cost_ids')
    def _compute_phase3_counts(self):
        for rec in self:
            rec.vendor_bill_count = len(rec.vendor_bill_ids.filtered(lambda b: b.state != 'cancel'))
            rec.landed_cost_count = len(rec.landed_cost_ids.filtered(lambda l: l.state != 'cancel'))

    def _classify_bill_line_cost(self, bill, line):
        label = f'{line.product_id.name or ""} {line.name or ""}'.lower()
        if any(k in label for k in ('duty', 'customs')):
            return 'duty'
        if 'freight' in label:
            return 'freight'
        if 'insurance' in label:
            return 'insurance'
        if 'c&f' in label or 'cnf' in label:
            return 'cnf'
        return bill.import_cost_type or 'other'

    @api.depends(
        'vendor_bill_ids.state',
        'vendor_bill_ids.amount_total_signed',
        'vendor_bill_ids.import_cost_type',
        'vendor_bill_ids.invoice_line_ids.balance',
        'vendor_bill_ids.invoice_line_ids.price_subtotal',
        'vendor_bill_ids.invoice_line_ids.product_id',
        'customs_clearance_ids.total_duty_amount',
        'customs_clearance_ids.duty_line_ids.amount',
        'customs_clearance_ids.duty_line_ids.is_recoverable',
        'customs_clearance_ids.state',
        'amount_total_company',
        'total_qty',
        'total_received_qty',
    )
    def _compute_cost_breakdown(self):
        for rec in self:
            freight = 0.0
            insurance = 0.0
            cnf = 0.0
            billed_duty = 0.0
            other = 0.0

            valid_bills = rec.vendor_bill_ids.filtered(
                lambda b: b.state != 'cancel' and b.import_cost_type != 'supplier'
            )
            for bill in valid_bills:
                prod_lines = bill.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
                if prod_lines:
                    bill_date = bill.invoice_date or bill.date or fields.Date.context_today(rec)
                    for line in prod_lines:
                        if line.balance:
                            line_bdt = abs(line.balance)
                        else:
                            line_bdt = bill.currency_id._convert(
                                abs(line.price_subtotal or 0.0),
                                bill.company_currency_id,
                                bill.company_id,
                                bill_date,
                            )
                        bucket = rec._classify_bill_line_cost(bill, line)
                        if bucket == 'freight':
                            freight += line_bdt
                        elif bucket == 'insurance':
                            insurance += line_bdt
                        elif bucket == 'cnf':
                            cnf += line_bdt
                        elif bucket == 'duty':
                            billed_duty += line_bdt
                        else:
                            other += line_bdt
                else:
                    amount_company = abs(bill.amount_total_signed or 0.0)
                    if bill.import_cost_type == 'freight':
                        freight += amount_company
                    elif bill.import_cost_type == 'insurance':
                        insurance += amount_company
                    elif bill.import_cost_type == 'cnf':
                        cnf += amount_company
                    elif bill.import_cost_type == 'duty':
                        billed_duty += amount_company
                    else:
                        other += amount_company

            # Customs non-recoverable duty (avoid double-counting when also billed on a Vendor Bill)
            clearance_duty = 0.0
            for clearance in rec.customs_clearance_ids.filtered(lambda c: c.state not in ('draft', 'cancelled')):
                clearance_duty += sum(clearance.duty_line_ids.filtered(lambda l: not l.is_recoverable).mapped('amount'))
            duty_total = max(billed_duty, clearance_duty)

            rec.cost_freight = freight
            rec.cost_insurance = insurance
            rec.cost_cnf = cnf
            rec.cost_customs_duty = duty_total
            rec.cost_other = other

            total_cost = (rec.amount_total_company or 0.0) + freight + insurance + cnf + duty_total + other
            rec.total_landed_cost_bdt = total_cost
            qty = rec.total_received_qty or rec.total_qty or 1.0
            rec.unit_landed_cost_bdt = total_cost / qty if qty else 0.0

    @api.depends(
        'vendor_bill_ids.state',
        'vendor_bill_ids.amount_total_signed',
        'vendor_bill_ids.import_cost_type',
        'landed_cost_ids.state',
        'landed_cost_ids.amount_total',
    )
    def _compute_clearing_reconciliation(self):
        for rec in self:
            acq_bills = rec.vendor_bill_ids.filtered(
                lambda b: b.state == 'posted' and b.import_cost_type != 'supplier'
            )
            billed = sum(abs(b.amount_total_signed or 0.0) for b in acq_bills)
            posted_lc = sum(rec.landed_cost_ids.filtered(lambda l: l.state == 'done').mapped('amount_total'))
            rec.billed_acquisition_cost_bdt = billed
            rec.posted_landed_cost_bdt = posted_lc
            rec.clearing_variance_bdt = billed - posted_lc

    @api.depends('line_ids.has_mismatch', 'line_ids.mismatch_summary')
    def _compute_mismatch(self):
        for rec in self:
            mismatched_lines = rec.line_ids.filtered('has_mismatch')
            rec.has_mismatch = bool(mismatched_lines)
            if mismatched_lines:
                rec.mismatch_summary = '\n'.join(
                    f'• {line.product_id.display_name}: {line.mismatch_summary}'
                    for line in mismatched_lines
                )
            else:
                rec.mismatch_summary = False

    def _check_mismatch_policy(self):
        """Enforce configurable CI/PL/BL mismatch policy before clearance, receipt, or landed cost."""
        policy = self.env['ir.config_parameter'].sudo().get_str('lc_flow.mismatch_policy', 'warn')
        for rec in self:
            if not rec.has_mismatch or rec.mismatch_approved:
                continue
            if policy == 'block':
                raise UserError(
                    _(
                        'Document Quantity / Unit Cost Mismatch detected on %(shp)s:\n%(details)s\n\n'
                        'Strict Block policy is active. An Import & LC Manager must click "Approve Mismatch" first.'
                    )
                    % {'shp': rec.display_name, 'details': rec.mismatch_summary}
                )
            # Policy == 'warn': require an explanation note and log warning in chatter
            if not rec.mismatch_note:
                raise UserError(
                    _(
                        'Document Mismatch detected on %(shp)s:\n%(details)s\n\n'
                        'Please enter a "Discrepancy / Mismatch Note" explaining the variance before proceeding.'
                    )
                    % {'shp': rec.display_name, 'details': rec.mismatch_summary}
                )
            rec.message_post(
                body=_('Proceeded with Mismatch Warning. Details:\n%(details)s\nNote: %(note)s')
                % {'details': rec.mismatch_summary, 'note': rec.mismatch_note}
            )

    def action_approve_mismatch(self):
        if not self.env.user.has_group('lc_flow.group_lc_manager'):
            raise UserError(_('Only an Import & LC Manager can approve document mismatches.'))
        for rec in self:
            rec.write({
                'mismatch_approved': True,
                'mismatch_approved_by': self.env.user.id,
            })
            rec.message_post(
                body=_('Document Mismatch approved by %(user)s. Summary:\n%(details)s')
                % {'user': self.env.user.name, 'details': rec.mismatch_summary or '-'}
            )

    @api.constrains('etd', 'eta')
    def _check_dates(self):
        for rec in self:
            if rec.etd and rec.eta and rec.eta < rec.etd:
                raise ValidationError(_('ETA cannot be earlier than ETD.'))

    @api.constrains('lc_id', 'state', 'line_ids', 'amount_total')
    def _check_lc_shipment_limits(self):
        for rec in self:
            if rec.state == 'cancelled' or not rec.lc_id:
                continue
            lc = rec.lc_id
            active_shipments = lc.shipment_ids.filtered(lambda s: s.state != 'cancelled')
            if not lc.allow_partial_shipment and len(active_shipments) > 1:
                raise ValidationError(
                    _('LC "%s" does not allow partial shipments.') % lc.display_name
                )
            total_shipped = sum(active_shipments.mapped('amount_total'))
            max_allowed = lc._get_max_allowed_shipment_amount()
            rounding = lc.currency_id.rounding or 0.01
            if float_compare(total_shipped, max_allowed, precision_rounding=rounding) > 0:
                raise ValidationError(
                    _(
                        'Total shipped value (%(shipped).2f) exceeds allowed LC limit '
                        '(%(limit).2f including %(tol).2f%% tolerance) for LC %(lc)s.'
                    )
                    % {
                        'shipped': total_shipped,
                        'limit': max_allowed,
                        'tol': lc.tolerance_percent,
                        'lc': lc.display_name,
                    }
                )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records.mapped('lc_id')._update_shipment_state()
        return records

    def write(self, vals):
        lcs_before = self.mapped('lc_id')
        if 'line_ids' in vals and 'mismatch_approved' not in vals:
            vals['mismatch_approved'] = False
            vals['mismatch_approved_by'] = False
        res = super().write(vals)
        if any(k in vals for k in ('state', 'line_ids', 'lc_id')):
            (lcs_before | self.mapped('lc_id'))._update_shipment_state()
        return res

    def unlink(self):
        lcs = self.mapped('lc_id')
        res = super().unlink()
        lcs._update_shipment_state()
        return res

    def _ensure_lc_active(self):
        for rec in self:
            if rec.lc_id.state not in ('opened', 'partial_shipped', 'fully_shipped'):
                raise UserError(
                    _('LC "%s" must be Opened before progressing shipment "%s".')
                    % (rec.lc_id.display_name, rec.display_name)
                )

    def action_book(self):
        self._ensure_state('draft', _('book'))
        self._ensure_lc_active()
        for rec in self:
            if not rec.line_ids:
                raise UserError(_('Add at least one product line before booking the shipment.'))
        self.write({'state': 'booked'})

    def action_mark_in_transit(self):
        self._ensure_state(('draft', 'booked'), _('mark as In Transit'))
        self._ensure_lc_active()
        for rec in self:
            if not rec.line_ids:
                raise UserError(_('Add at least one product line before marking In Transit.'))
            if not rec.bl_awb_number:
                raise UserError(_('Please enter the BL / AWB Number before marking In Transit.'))
        self.write({'state': 'in_transit'})

    def action_mark_arrived(self):
        self._ensure_state('in_transit', _('mark as Arrived'))
        for rec in self:
            vals = {'state': 'arrived'}
            if not rec.actual_arrival_date:
                vals['actual_arrival_date'] = fields.Date.context_today(rec)
            rec.write(vals)

    def action_mark_cleared(self):
        self._ensure_state('arrived', _('mark as Customs Cleared'))
        self._check_mismatch_policy()
        self.write({'state': 'cleared'})

    def _sync_received_qty_from_pickings(self, overwrite=False):
        """Sync line received_qty from net validated warehouse pickings (incoming minus returns)."""
        for rec in self:
            done_pickings = rec.picking_ids.filtered(lambda p: p.state == 'done')
            if not done_pickings and rec.purchase_order_id:
                done_pickings = rec.purchase_order_id.picking_ids.filtered(lambda p: p.state == 'done')
            if not done_pickings:
                continue
            qty_by_product = {}
            for move in done_pickings.mapped('move_ids').filtered(lambda m: m.state == 'done'):
                sign = 1.0 if move.picking_type_id.code == 'incoming' else -1.0
                qty_by_product[move.product_id.id] = qty_by_product.get(move.product_id.id, 0.0) + sign * move.quantity
            for line in rec.line_ids:
                if overwrite or not line.received_qty:
                    net_qty = max(qty_by_product.get(line.product_id.id, 0.0), 0.0)
                    if net_qty:
                        line.received_qty = net_qty

    def action_sync_received_qty(self):
        self._sync_received_qty_from_pickings(overwrite=True)
        return True

    def action_mark_received(self):
        self._ensure_state(('arrived', 'cleared'), _('mark as Goods Received'))
        self._check_mismatch_policy()
        self._sync_received_qty_from_pickings(overwrite=False)
        self.write({'state': 'received'})

    def action_create_customs_clearance(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Customs Clearance'),
            'res_model': 'lc.customs.clearance',
            'view_mode': 'form',
            'context': {
                'default_shipment_id': self.id,
                'default_customs_house_id': self.pod_id.id,
            },
        }

    def action_view_customs_clearance(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Customs Clearance'),
            'res_model': 'lc.customs.clearance',
            'view_mode': 'list,form',
            'domain': [('shipment_id', '=', self.id)],
            'context': {'default_shipment_id': self.id},
        }

    def action_view_documents(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Trade Documents'),
            'res_model': 'lc.document',
            'view_mode': 'list,form',
            'domain': [('shipment_id', '=', self.id)],
            'context': {'default_shipment_id': self.id, 'default_lc_id': self.lc_id.id},
        }

    def action_view_pickings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Warehouse Receipts'),
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('lc_shipment_id', '=', self.id)],
            'context': {'default_lc_shipment_id': self.id, 'default_lc_id': self.lc_id.id},
        }

    def action_create_vendor_bill(self):
        """Open a new Vendor Bill form pre-linked to this Shipment and its Letter of Credit."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('New Vendor Bill'),
            'res_model': 'account.move',
            'view_mode': 'form',
            'context': {
                'default_move_type': 'in_invoice',
                'default_lc_id': self.lc_id.id,
                'default_lc_shipment_id': self.id,
            },
        }

    def action_view_vendor_bills(self):
        self.ensure_one()
        if not self.vendor_bill_count:
            return self.action_create_vendor_bill()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Vendor Bills'),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('lc_shipment_id', '=', self.id), ('move_type', '=', 'in_invoice')],
            'context': {
                'default_lc_shipment_id': self.id,
                'default_lc_id': self.lc_id.id,
                'default_move_type': 'in_invoice',
            },
        }

    def action_view_landed_costs(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Landed Costs'),
            'res_model': 'stock.landed.cost',
            'view_mode': 'list,form',
            'domain': [('lc_shipment_id', '=', self.id)],
            'context': {
                'default_lc_shipment_id': self.id,
                'default_lc_id': self.lc_id.id,
            },
        }

    def action_create_landed_cost(self):
        """Helper to create a draft Landed Cost record pre-linked to picking and shipment."""
        self.ensure_one()
        self._check_mismatch_policy()
        incoming_pickings = self.picking_ids.filtered(
            lambda p: p.picking_type_code == 'incoming'
            and p.state == 'done'
            and not p.return_ids.filtered(lambda r: r.state == 'done')
        )
        if not incoming_pickings and self.purchase_order_id:
            incoming_pickings = self.purchase_order_id.picking_ids.filtered(
                lambda p: p.picking_type_code == 'incoming'
                and p.state == 'done'
                and not p.return_ids.filtered(lambda r: r.state == 'done')
            )

        # Auto-pull un-landed posted acquisition Vendor Bill lines (Freight, Insurance, C&F, Duty)
        done_bill_ids = set(
            self.landed_cost_ids.filtered(lambda lc_c: lc_c.state == 'done' and lc_c.vendor_bill_id)
            .mapped('vendor_bill_id')
            .ids
        )
        unlanded_bills = self.vendor_bill_ids.filtered(
            lambda b: b.state == 'posted'
            and b.move_type == 'in_invoice'
            and b.import_cost_type != 'supplier'
            and b.id not in done_bill_ids
            and b.line_ids.filtered(lambda l: l.is_landed_costs_line)
        )
        company = self.company_id or self.env.company
        cost_line_cmds = []
        for bill in unlanded_bills:
            bill_date = bill.invoice_date or bill.date or fields.Date.context_today(self)
            for bl in bill.line_ids.filtered(lambda l: l.is_landed_costs_line):
                price_bdt = bl.currency_id._convert(
                    bl.price_subtotal, bl.company_currency_id, bl.company_id, bill_date
                )
                acc_id = (
                    bl.account_id.id
                    or (company.lc_clearing_account_id.id if company.lc_clearing_account_id else False)
                    or bl.product_id.product_tmpl_id.get_product_accounts()['expense'].id
                )
                cost_line_cmds.append(Command.create({
                    'product_id': bl.product_id.id,
                    'name': bl.name or bl.product_id.name,
                    'account_id': acc_id,
                    'price_unit': price_bdt,
                    'split_method': bl.product_id.split_method_landed_cost or 'equal',
                }))

        cost_vals = {
            'lc_id': self.lc_id.id,
            'lc_shipment_id': self.id,
            'customs_clearance_id': self.customs_clearance_ids[:1].id if self.customs_clearance_ids else False,
            'target_model': 'picking',
            'picking_ids': [Command.set(incoming_pickings.ids)],
        }
        if len(unlanded_bills) == 1:
            cost_vals['vendor_bill_id'] = unlanded_bills.id
        if cost_line_cmds:
            cost_vals['cost_lines'] = cost_line_cmds

        cost = self.env['stock.landed.cost'].create(cost_vals)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Landed Cost'),
            'res_model': 'stock.landed.cost',
            'res_id': cost.id,
            'view_mode': 'form',
        }

    def action_cancel(self):
        self._ensure_state(('draft', 'booked', 'in_transit'), _('cancel'))
        self.write({'state': 'cancelled'})

    def action_reset_draft(self):
        self._ensure_state('cancelled', _('reset to draft'))
        self.write({'state': 'draft'})


class LcShipmentLine(models.Model):
    _name = 'lc.shipment.line'
    _description = 'Import Shipment Line'
    _inherit = ['lc.trade.line.mixin']

    shipment_id = fields.Many2one(
        'lc.shipment',
        string='Shipment',
        required=True,
        ondelete='cascade',
        index=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='shipment_id.currency_id',
        store=True,
        readonly=True,
    )
    pi_line_id = fields.Many2one(
        'lc.proforma.invoice.line',
        string='PI Line',
        ondelete='set null',
    )
    pi_qty = fields.Float(
        string='PI Qty',
        related='pi_line_id.product_qty',
        readonly=True,
        digits='Product Unit',
    )
    pi_price_unit = fields.Float(
        string='PI Unit Cost',
        related='pi_line_id.price_unit',
        readonly=True,
        digits='Product Price',
    )
    pl_qty = fields.Float(
        string='PL Qty',
        digits='Product Unit',
        default=0.0,
        help='Quantity as per Packing List (leave 0 if not yet entered).',
    )
    bl_qty = fields.Float(
        string='BL Qty',
        digits='Product Unit',
        default=0.0,
        help='Quantity as per Bill of Lading / AWB (leave 0 if not yet entered).',
    )
    qty_variance_ci_pl = fields.Float(
        string='CI vs PL Diff',
        compute='_compute_line_mismatch',
        store=True,
        digits='Product Unit',
    )
    price_variance_pi_ci = fields.Float(
        string='Unit Cost Diff',
        compute='_compute_line_mismatch',
        store=True,
        digits='Product Price',
    )
    has_mismatch = fields.Boolean(
        string='Mismatch',
        compute='_compute_line_mismatch',
        store=True,
    )
    mismatch_summary = fields.Char(
        string='Mismatch Details',
        compute='_compute_line_mismatch',
        store=True,
    )

    # Warehouse Receiving & Shortage / Damage tracking
    received_qty = fields.Float(
        string='Received Qty',
        digits='Product Unit',
        default=0.0,
        help='Actual quantity received in good condition in warehouse.',
    )
    damaged_qty = fields.Float(
        string='Damaged Qty',
        digits='Product Unit',
        default=0.0,
        help='Quantity received in damaged / defective condition.',
    )
    short_qty = fields.Float(
        string='Short / Missing Qty',
        compute='_compute_short_qty',
        store=True,
        digits='Product Unit',
        help='Missing quantity: Shipped Qty - (Received Qty + Damaged Qty).',
    )

    @api.depends('product_qty', 'received_qty', 'damaged_qty')
    def _compute_short_qty(self):
        for line in self:
            line.short_qty = max(line.product_qty - (line.received_qty + line.damaged_qty), 0.0)

    @api.depends('product_qty', 'price_unit', 'pl_qty', 'bl_qty', 'pi_line_id', 'pi_qty', 'pi_price_unit')
    def _compute_line_mismatch(self):
        for line in self:
            issues = []
            ci_pl_diff = 0.0
            price_diff = 0.0

            if line.pl_qty and float_compare(line.product_qty, line.pl_qty, precision_digits=2) != 0:
                ci_pl_diff = line.product_qty - line.pl_qty
                issues.append(f'CI vs PL Qty: {ci_pl_diff:+.2f}')

            if line.bl_qty and float_compare(line.product_qty, line.bl_qty, precision_digits=2) != 0:
                bl_diff = line.product_qty - line.bl_qty
                issues.append(f'CI vs BL Qty: {bl_diff:+.2f}')

            if line.pi_line_id and float_compare(line.price_unit, line.pi_price_unit, precision_digits=4) != 0:
                price_diff = line.price_unit - line.pi_price_unit
                issues.append(f'Unit Cost vs PI: {price_diff:+.2f}')

            line.qty_variance_ci_pl = ci_pl_diff
            line.price_variance_pi_ci = price_diff
            line.has_mismatch = bool(issues)
            line.mismatch_summary = ' | '.join(issues) if issues else False

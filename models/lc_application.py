from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_compare


class LcApplication(models.Model):
    """Commercial Bank Letter of Credit (LC Master)."""

    _name = 'lc.application'
    _description = 'Letter of Credit (LC Master)'
    _inherit = [
        'mail.thread',
        'mail.activity.mixin',
        'lc.sequence.mixin',
        'lc.company.currency.mixin',
        'lc.state.guard.mixin',
    ]
    _order = 'application_date desc, id desc'

    _sequence_code = 'lc.application'

    lc_number = fields.Char(
        string='Bank LC Number',
        copy=False,
        index='trigram',
        tracking=True,
        help='Official LC number issued by the commercial bank.',
    )
    lc_type_id = fields.Many2one(
        'lc.type',
        string='LC Type',
        required=True,
        tracking=True,
    )
    payment_timing = fields.Selection(
        related='lc_type_id.payment_timing',
        readonly=True,
        store=True,
    )
    usance_days = fields.Integer(
        string='Usance Days',
        compute='_compute_usance_days',
        store=True,
        readonly=False,
        tracking=True,
    )

    partner_id = fields.Many2one(
        'res.partner',
        string='Beneficiary (Supplier)',
        required=True,
        tracking=True,
    )
    issuing_bank_id = fields.Many2one(
        'res.partner',
        string='Issuing Bank',
        tracking=True,
    )
    advising_bank_id = fields.Many2one(
        'res.partner',
        string='Advising Bank',
        tracking=True,
    )
    bank_branch = fields.Char(string='Issuing Bank Branch')

    pi_ids = fields.Many2many(
        'lc.proforma.invoice',
        'lc_application_pi_rel',
        'lc_id',
        'pi_id',
        string='Proforma Invoices',
    )
    purchase_order_ids = fields.Many2many(
        'purchase.order',
        'lc_application_purchase_rel',
        'lc_id',
        'purchase_id',
        string='Purchase Orders',
    )
    incoterm_id = fields.Many2one('account.incoterms', string='Incoterm', tracking=True)

    application_date = fields.Date(
        string='Application Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    issue_date = fields.Date(string='LC Issue Date', tracking=True)
    latest_shipment_date = fields.Date(string='Latest Shipment Date', tracking=True)
    expiry_date = fields.Date(string='LC Expiry Date', tracking=True)

    lc_amount = fields.Monetary(
        string='LC Amount',
        required=True,
        currency_field='currency_id',
        tracking=True,
    )
    lc_amount_company = fields.Monetary(
        string='LC Amount (Company Currency)',
        compute='_compute_lc_amount_company',
        store=True,
        currency_field='company_currency_id',
    )
    tolerance_percent = fields.Float(
        string='Tolerance (%)',
        default=0.0,
        help='Allowed over-shipment tolerance percentage under LC terms.',
    )

    allow_partial_shipment = fields.Boolean(string='Allow Partial Shipment', default=True, tracking=True)
    allow_transshipment = fields.Boolean(string='Allow Transshipment', default=True, tracking=True)
    pol_id = fields.Many2one('lc.port', string='Port of Loading')
    pod_id = fields.Many2one('lc.port', string='Port of Discharge')

    # Margin & Bank Charges (Collateral / Fee tracking — kept separate from inventory cost)
    margin_percent = fields.Float(string='Required Margin (%)', default=0.0, tracking=True)
    required_margin_amount = fields.Monetary(
        string='Required Margin Amount',
        compute='_compute_required_margin_amount',
        store=True,
        currency_field='company_currency_id',
    )
    actual_margin_paid = fields.Monetary(
        string='Actual Margin Paid',
        currency_field='company_currency_id',
        tracking=True,
    )
    margin_payment_date = fields.Date(string='Margin Payment Date')
    margin_refund_amount = fields.Monetary(
        string='Margin Refunded / Adjusted',
        currency_field='company_currency_id',
        tracking=True,
    )
    bank_charges_amount = fields.Monetary(
        string='Bank Charges & Commission',
        currency_field='company_currency_id',
        tracking=True,
    )
    bank_journal_id = fields.Many2one(
        'account.journal',
        string='Payment Bank Journal',
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]",
        help='Bank journal used to pay LC margin deposit and bank charges.',
    )
    margin_move_id = fields.Many2one(
        'account.move',
        string='Margin & Charges Entry',
        readonly=True,
        copy=False,
    )
    ltr_loan_amount = fields.Monetary(
        string='LTR / UPAS Loan (BDT)',
        currency_field='company_currency_id',
        tracking=True,
        copy=False,
    )
    settled_fcy_amount = fields.Monetary(
        string='Settled LC Amount (FCY)',
        currency_field='currency_id',
        tracking=True,
        copy=False,
    )
    is_fully_settled = fields.Boolean(
        string='LC Fully Settled',
        compute='_compute_is_fully_settled',
    )
    recorded_fx_diff = fields.Monetary(
        string='FX Loss / (Gain) (BDT)',
        currency_field='company_currency_id',
        tracking=True,
        copy=False,
    )
    accounting_move_ids = fields.One2many(
        'account.move',
        'lc_id',
        string='LC Accounting Entries',
    )
    accounting_move_count = fields.Integer(
        string='Accounting Entries',
        compute='_compute_accounting_move_count',
    )
    summary_customs_duty_bdt = fields.Monetary(
        string='Customs Duty (Cost)',
        currency_field='company_currency_id',
        compute='_compute_financial_summary',
    )
    summary_vat_ait_bdt = fields.Monetary(
        string='Recoverable VAT & AIT',
        currency_field='company_currency_id',
        compute='_compute_financial_summary',
    )
    summary_cnf_freight_bdt = fields.Monetary(
        string='Freight, Insurance & C&F',
        currency_field='company_currency_id',
        compute='_compute_financial_summary',
    )
    summary_total_landed_bdt = fields.Monetary(
        string='Total Landed Cost (BDT)',
        currency_field='company_currency_id',
        compute='_compute_financial_summary',
    )
    summary_total_acquisition_bdt = fields.Monetary(
        string='Total LC Acquisition Cost (BDT)',
        currency_field='company_currency_id',
        compute='_compute_financial_summary',
    )

    amendment_ids = fields.One2many('lc.amendment', 'lc_id', string='Amendments')
    shipment_ids = fields.One2many('lc.shipment', 'lc_id', string='Shipments')
    document_ids = fields.One2many('lc.document', 'lc_id', string='Trade Documents')

    # Mandatory LC Lifecycle Milestones & Progress
    step_pi_po_done = fields.Boolean(string='1. PI & PO Linked', compute='_compute_mandatory_progress')
    step_lc_opened_done = fields.Boolean(string='2. LC Opened & Bank Ref', compute='_compute_mandatory_progress')
    step_shipped_done = fields.Boolean(string='3. Shipment Booked / Shipped', compute='_compute_mandatory_progress')
    step_docs_verified_done = fields.Boolean(string='4. Trade Docs Verified', compute='_compute_mandatory_progress')
    step_customs_released_done = fields.Boolean(string='5. Customs B/E Released', compute='_compute_mandatory_progress')
    step_goods_received_done = fields.Boolean(string='6. Goods Received', compute='_compute_mandatory_progress')
    step_landed_cost_done = fields.Boolean(string='7. Landed Cost Posted', compute='_compute_mandatory_progress')
    step_bills_settled_done = fields.Boolean(string='8. Vendor Bills Posted', compute='_compute_mandatory_progress')
    mandatory_steps_done = fields.Integer(string='Steps Completed', compute='_compute_mandatory_progress')
    mandatory_steps_total = fields.Integer(string='Total Mandatory Steps', compute='_compute_mandatory_progress')
    mandatory_progress_pct = fields.Float(string='LC Progress (%)', compute='_compute_mandatory_progress')
    shipping_mode_badge = fields.Char(string='Shipment Mode', compute='_compute_mandatory_progress')
    last_stage_label = fields.Char(string='Last Completed Stage', compute='_compute_mandatory_progress')

    shipped_amount = fields.Monetary(
        string='Total Shipped Amount',
        compute='_compute_shipment_utilization',
        store=True,
        currency_field='currency_id',
    )
    remaining_amount = fields.Monetary(
        string='Remaining LC Balance',
        compute='_compute_shipment_utilization',
        store=True,
        currency_field='currency_id',
    )
    utilization_rate = fields.Float(
        string='Utilization (%)',
        compute='_compute_shipment_utilization',
        store=True,
    )

    pi_count = fields.Integer(compute='_compute_related_counts')
    purchase_order_count = fields.Integer(compute='_compute_related_counts')
    amendment_count = fields.Integer(compute='_compute_related_counts')
    shipment_count = fields.Integer(compute='_compute_related_counts')

    notes = fields.Text(string='LC Conditions & Remarks')

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('submitted', 'Submitted to Bank'),
            ('opened', 'LC Opened'),
            ('partial_shipped', 'Partially Shipped'),
            ('fully_shipped', 'Fully Shipped'),
            ('closed', 'Closed'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        copy=False,
        tracking=True,
    )

    @api.onchange('partner_id')
    def _onchange_partner_default_issuing_bank(self):
        for rec in self:
            if rec.partner_id and rec.partner_id.default_issuing_bank_id:
                rec.issuing_bank_id = rec.partner_id.default_issuing_bank_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('partner_id') and not vals.get('issuing_bank_id'):
                partner = self.env['res.partner'].browse(vals['partner_id'])
                if partner.default_issuing_bank_id:
                    vals['issuing_bank_id'] = partner.default_issuing_bank_id.id
        return super().create(vals_list)

    @api.depends('lc_type_id')
    def _compute_usance_days(self):
        for rec in self:
            if rec.lc_type_id:
                rec.usance_days = rec.lc_type_id.default_usance_days

    @api.depends('lc_amount', 'currency_id', 'company_id', 'issue_date', 'application_date')
    def _compute_lc_amount_company(self):
        for rec in self:
            rec.lc_amount_company = rec._convert_to_company_currency(
                rec.lc_amount,
                date=rec.issue_date or rec.application_date,
            )

    @api.depends('lc_amount_company', 'margin_percent')
    def _compute_required_margin_amount(self):
        for rec in self:
            rec.required_margin_amount = (rec.lc_amount_company or 0.0) * (rec.margin_percent or 0.0) / 100.0

    @api.depends('lc_amount', 'shipment_ids.amount_total', 'shipment_ids.state')
    def _compute_shipment_utilization(self):
        for rec in self:
            active_shipments = rec.shipment_ids.filtered(lambda s: s.state != 'cancelled')
            shipped = sum(active_shipments.mapped('amount_total'))
            rec.shipped_amount = shipped
            rec.remaining_amount = max((rec.lc_amount or 0.0) - shipped, 0.0)
            rec.utilization_rate = (shipped / rec.lc_amount * 100.0) if rec.lc_amount else 0.0

    @api.depends('pi_ids', 'purchase_order_ids', 'amendment_ids', 'shipment_ids')
    def _compute_related_counts(self):
        for rec in self:
            rec.pi_count = len(rec.pi_ids)
            rec.purchase_order_count = len(rec.purchase_order_ids)
            rec.amendment_count = len(rec.amendment_ids)
            rec.shipment_count = len(rec.shipment_ids.filtered(lambda s: s.state != 'cancelled'))

    @api.depends(
        'state', 'lc_number', 'pi_ids.state', 'purchase_order_ids.state',
        'shipment_ids.state', 'shipment_ids.customs_clearance_ids.state',
        'document_ids.state', 'utilization_rate',
    )
    def _compute_mandatory_progress(self):
        LandedCost = self.env['stock.landed.cost']
        AccountMove = self.env['account.move']
        for rec in self:
            active_pis = rec.pi_ids.filtered(lambda p: p.state != 'cancelled')
            active_pos = rec.purchase_order_ids.filtered(lambda po: po.state != 'cancel')
            active_shps = rec.shipment_ids.filtered(lambda s: s.state != 'cancelled')
            shipped_shps = active_shps.filtered(lambda s: s.state != 'draft')

            s1 = bool(active_pis and active_pos)
            s2 = rec.state in ('opened', 'partial_shipped', 'fully_shipped', 'closed') and bool(rec.lc_number)
            s3 = bool(shipped_shps)
            s4 = bool(rec.document_ids.filtered(lambda d: d.state == 'verified'))
            s5 = bool(active_shps.mapped('customs_clearance_ids').filtered(lambda c: c.state in ('released', 'delivered')))
            s6 = bool(active_shps.filtered(lambda s: s.state == 'received'))
            s7 = bool(LandedCost.search_count([('lc_id', '=', rec.id), ('state', '=', 'done')]))
            s8 = bool(AccountMove.search_count([
                ('lc_id', '=', rec.id),
                ('move_type', '=', 'in_invoice'),
                ('state', '=', 'posted'),
            ]))

            steps = [
                (s1, _('PI & PO Linked')),
                (s2, _('LC Opened')),
                (s3, _('Shipped')),
                (s4, _('Docs Verified')),
                (s5, _('Customs Released')),
                (s6, _('Goods Received')),
                (s7, _('Landed Cost Posted')),
                (s8, _('Bills Posted')),
            ]
            done_count = sum(1 for flag, _label in steps if flag)
            total_count = len(steps)

            last_label = _('Draft / Not Started')
            for flag, label in steps:
                if flag:
                    last_label = label

            if not shipped_shps:
                ship_badge = _('Not Shipped')
            elif rec.state == 'fully_shipped' or rec.utilization_rate >= 99.9:
                ship_badge = _('Full (100%)')
            else:
                ship_badge = _('Partial (%s%%)', f'{round(rec.utilization_rate, 0):.0f}')

            rec.step_pi_po_done = s1
            rec.step_lc_opened_done = s2
            rec.step_shipped_done = s3
            rec.step_docs_verified_done = s4
            rec.step_customs_released_done = s5
            rec.step_goods_received_done = s6
            rec.step_landed_cost_done = s7
            rec.step_bills_settled_done = s8
            rec.mandatory_steps_done = done_count
            rec.mandatory_steps_total = total_count
            rec.mandatory_progress_pct = round((done_count / total_count) * 100.0, 1)
            rec.shipping_mode_badge = ship_badge
            rec.last_stage_label = f'{last_label} ({done_count}/{total_count})'

    @api.constrains('lc_number', 'company_id')
    def _check_unique_lc_number(self):
        for rec in self:
            if rec.lc_number:
                duplicate = self.search_count([
                    ('id', '!=', rec.id),
                    ('company_id', '=', rec.company_id.id),
                    ('lc_number', '=', rec.lc_number),
                ])
                if duplicate:
                    raise ValidationError(
                        _('Bank LC Number "%s" already exists for this company.') % rec.lc_number
                    )

    @api.constrains('lc_amount', 'margin_percent', 'actual_margin_paid', 'bank_charges_amount', 'tolerance_percent')
    def _check_amounts(self):
        for rec in self:
            if rec.lc_amount <= 0:
                raise ValidationError(_('LC Amount must be greater than zero.'))
            if not (0.0 <= rec.margin_percent <= 100.0):
                raise ValidationError(_('Margin percentage must be between 0 and 100.'))
            if rec.actual_margin_paid < 0 or rec.bank_charges_amount < 0:
                raise ValidationError(_('Margin paid and bank charges cannot be negative.'))
            if not (0.0 <= rec.tolerance_percent <= 25.0):
                raise ValidationError(_('Tolerance percentage must be between 0 and 25.'))

    @api.constrains('issue_date', 'latest_shipment_date', 'expiry_date')
    def _check_dates(self):
        for rec in self:
            if rec.issue_date and rec.latest_shipment_date and rec.latest_shipment_date < rec.issue_date:
                raise ValidationError(_('Latest shipment date cannot be earlier than LC issue date.'))
            if rec.latest_shipment_date and rec.expiry_date and rec.expiry_date < rec.latest_shipment_date:
                raise ValidationError(_('LC expiry date cannot be earlier than latest shipment date.'))
            if rec.issue_date and rec.expiry_date and rec.expiry_date < rec.issue_date:
                raise ValidationError(_('LC expiry date cannot be earlier than LC issue date.'))

    def _get_max_allowed_shipment_amount(self):
        self.ensure_one()
        return self.lc_amount * (1.0 + (self.tolerance_percent or 0.0) / 100.0)

    def _update_shipment_state(self):
        """Synchronize LC shipping progress based on active shipments."""
        for rec in self:
            if rec.state not in ('opened', 'partial_shipped', 'fully_shipped'):
                continue
            active_shipments = rec.shipment_ids.filtered(lambda s: s.state != 'cancelled')
            if not active_shipments:
                rec.state = 'opened'
                continue
            rounding = rec.currency_id.rounding or 0.01
            if float_compare(rec.shipped_amount, rec.lc_amount, precision_rounding=rounding) >= 0:
                rec.state = 'fully_shipped'
            else:
                rec.state = 'partial_shipped'

    def action_submit(self):
        self._ensure_state('draft', _('submit to bank'))
        self.write({'state': 'submitted'})

    def action_open(self):
        self._ensure_state(('draft', 'submitted'), _('mark as opened'))
        for rec in self:
            if not rec.lc_number:
                raise UserError(_('Please enter the Bank LC Number before marking the LC as opened.'))
            if not rec.issue_date or not rec.expiry_date:
                raise UserError(_('Please set both LC Issue Date and Expiry Date before opening.'))
        self.write({'state': 'opened'})
        for rec in self:
            rec.pi_ids.filtered(lambda p: p.state in ('confirmed', 'po_created')).write({'state': 'lc_opened'})
            if rec.purchase_order_ids:
                rec.purchase_order_ids.write({'lc_ids': [Command.link(rec.id)]})

    def action_create_shipment(self):
        self._ensure_state(('opened', 'partial_shipped', 'fully_shipped'), _('create a shipment'))
        self.ensure_one()
        if not self.allow_partial_shipment and self.shipment_ids.filtered(lambda s: s.state != 'cancelled'):
            raise UserError(_('Partial shipments are not allowed under this LC.'))
        shipment = self.env['lc.shipment'].create(self._prepare_shipment_vals())
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import Shipment'),
            'res_model': 'lc.shipment',
            'res_id': shipment.id,
            'view_mode': 'form',
        }

    def _prepare_shipment_vals(self):
        """Prepare shipment defaults including remaining unshipped PI quantities."""
        self.ensure_one()
        shipped_by_pi_line = {}
        for ship_line in self.shipment_ids.filtered(lambda s: s.state != 'cancelled').mapped('line_ids'):
            if ship_line.pi_line_id:
                shipped_by_pi_line[ship_line.pi_line_id.id] = (
                    shipped_by_pi_line.get(ship_line.pi_line_id.id, 0.0) + ship_line.product_qty
                )

        line_commands = []
        for pi_line in self.pi_ids.mapped('line_ids'):
            already_shipped = shipped_by_pi_line.get(pi_line.id, 0.0)
            remaining_qty = pi_line.product_qty - already_shipped
            if remaining_qty > 0:
                vals = pi_line._prepare_base_line_vals()
                vals['product_qty'] = remaining_qty
                vals['pi_line_id'] = pi_line.id
                line_commands.append(Command.create(vals))

        return {
            'lc_id': self.id,
            'purchase_order_id': self.purchase_order_ids[:1].id,
            'pol_id': self.pol_id.id,
            'pod_id': self.pod_id.id,
            'line_ids': line_commands,
        }

    def action_create_amendment(self):
        self._ensure_state(('opened', 'partial_shipped'), _('create an amendment'))
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('New LC Amendment'),
            'res_model': 'lc.amendment',
            'view_mode': 'form',
            'context': {
                'default_lc_id': self.id,
                'default_amendment_type': 'expiry_date',
            },
        }

    def action_close(self):
        self._ensure_state(('opened', 'partial_shipped', 'fully_shipped'), _('close'))
        self.write({'state': 'closed'})

    def action_cancel(self):
        self._ensure_state(('draft', 'submitted', 'opened'), _('cancel'))
        for rec in self:
            if rec.shipment_ids.filtered(lambda s: s.state != 'cancelled'):
                raise UserError(_('Cancel active shipments before cancelling this LC.'))
        self.write({'state': 'cancelled'})

    def action_reset_draft(self):
        self._ensure_state('cancelled', _('reset to draft'))
        self.write({'state': 'draft'})

    def _open_related_records(self, title, model, domain, extra_ctx=None):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': title,
            'res_model': model,
            'view_mode': 'list,form',
            'domain': domain,
            'context': extra_ctx or {},
        }

    def action_view_pis(self):
        return self._open_related_records(
            _('Proforma Invoices'), 'lc.proforma.invoice', [('id', 'in', self.pi_ids.ids)]
        )

    def action_view_purchase_orders(self):
        return self._open_related_records(
            _('Purchase Orders'), 'purchase.order', [('id', 'in', self.purchase_order_ids.ids)]
        )

    def action_view_amendments(self):
        return self._open_related_records(
            _('LC Amendments'),
            'lc.amendment',
            [('lc_id', '=', self.id)],
            {'default_lc_id': self.id},
        )

    def action_view_shipments(self):
        return self._open_related_records(
            _('Shipments'),
            'lc.shipment',
            [('lc_id', '=', self.id)],
            {'default_lc_id': self.id},
        )

    @api.depends('accounting_move_ids')
    def _compute_accounting_move_count(self):
        for rec in self:
            rec.accounting_move_count = len(rec.accounting_move_ids)

    @api.depends('settled_fcy_amount', 'lc_amount', 'currency_id')
    def _compute_is_fully_settled(self):
        for rec in self:
            rounding = rec.currency_id.rounding or 0.01
            rec.is_fully_settled = bool(
                rec.lc_amount
                and float_compare(rec.settled_fcy_amount or 0.0, rec.lc_amount, precision_rounding=rounding) >= 0
            )

    @api.depends(
        'lc_amount_company',
        'bank_charges_amount',
        'recorded_fx_diff',
        'shipment_ids.cost_freight',
        'shipment_ids.cost_insurance',
        'shipment_ids.cost_cnf',
        'shipment_ids.cost_other',
        'shipment_ids.cost_customs_duty',
        'shipment_ids.total_landed_cost_bdt',
        'shipment_ids.customs_clearance_ids.duty_line_ids.amount',
        'shipment_ids.customs_clearance_ids.duty_line_ids.is_recoverable',
    )
    def _compute_financial_summary(self):
        for rec in self:
            shipments = rec.shipment_ids.filtered(lambda s: s.state != 'cancelled')
            clearances = shipments.mapped('customs_clearance_ids').filtered(lambda c: c.state != 'cancelled')
            duty_lines = clearances.mapped('duty_line_ids')
            rec.summary_vat_ait_bdt = sum(duty_lines.filtered(lambda l: l.is_recoverable).mapped('amount'))
            rec.summary_customs_duty_bdt = sum(duty_lines.filtered(lambda l: not l.is_recoverable).mapped('amount'))
            rec.summary_cnf_freight_bdt = sum(
                (s.cost_freight or 0.0) + (s.cost_insurance or 0.0) + (s.cost_cnf or 0.0) + (s.cost_other or 0.0)
                for s in shipments
            )
            rec.summary_total_landed_bdt = sum(shipments.mapped('total_landed_cost_bdt'))
            rec.summary_total_acquisition_bdt = (
                (rec.lc_amount_company or 0.0)
                + (rec.bank_charges_amount or 0.0)
                + (rec.recorded_fx_diff or 0.0)
                + rec.summary_total_landed_bdt
            )

    def action_view_accounting_moves(self):
        return self._open_related_records(
            _('LC Accounting Entries'),
            'account.move',
            [('lc_id', '=', self.id)],
            {'default_lc_id': self.id},
        )

    def action_post_margin_charges(self):
        """Post Journal Entry for LC Margin Deposit and Bank Charges."""
        self.ensure_one()
        if self.margin_move_id and self.margin_move_id.state == 'posted':
            raise UserError(_('Margin & Bank Charges journal entry (%s) is already posted.') % self.margin_move_id.name)
        margin = round(self.actual_margin_paid or 0.0, 2)
        charges = round(self.bank_charges_amount or 0.0, 2)
        total = round(margin + charges, 2)
        if total <= 0:
            raise UserError(_('Please enter Actual Margin Paid or Bank Charges & Commission before posting.'))

        company = self.company_id or self.env.company
        if margin > 0 and not company.lc_margin_account_id:
            raise UserError(_('Please configure LC Margin Deposit Account in Import & LC Settings (or click Auto-Setup LC Accounts).'))
        if charges > 0 and not company.lc_bank_charges_account_id:
            raise UserError(_('Please configure LC Bank Charges Account in Import & LC Settings (or click Auto-Setup LC Accounts).'))

        bank_journal = self.bank_journal_id or self.env['account.journal'].search(
            [('company_id', '=', company.id), ('type', '=', 'bank')], limit=1
        )
        if not bank_journal or not bank_journal.default_account_id:
            raise UserError(_('Please select a Payment Bank Journal with a default account.'))

        misc_journal = company.lc_default_journal_id or bank_journal
        line_vals = []
        if margin > 0:
            line_vals.append((0, 0, {
                'name': _('LC Margin Deposit: %s') % (self.lc_number or self.name),
                'account_id': company.lc_margin_account_id.id,
                'debit': margin,
                'credit': 0.0,
            }))
        if charges > 0:
            line_vals.append((0, 0, {
                'name': _('LC Bank Charges & Commission: %s') % (self.lc_number or self.name),
                'account_id': company.lc_bank_charges_account_id.id,
                'debit': charges,
                'credit': 0.0,
            }))
        line_vals.append((0, 0, {
            'name': _('Bank Payment for LC Margin/Charges: %s') % (self.lc_number or self.name),
            'account_id': bank_journal.default_account_id.id,
            'debit': 0.0,
            'credit': total,
        }))

        move = self.env['account.move'].create({
            'move_type': 'entry',
            'date': self.margin_payment_date or self.issue_date or fields.Date.context_today(self),
            'journal_id': misc_journal.id,
            'ref': _('LC Margin & Charges - %s') % (self.lc_number or self.name),
            'lc_id': self.id,
            'import_cost_type': 'bank',
            'line_ids': line_vals,
        })
        move.action_post()
        self.margin_move_id = move.id
        self.message_post(body=_('Posted Margin & Bank Charges Journal Entry: <b>%s</b> (%s BDT).') % (move.name, total))
        return True

    def action_open_settlement_wizard(self):
        """Open wizard to settle LC via Margin, LTR Loan, or Cash and record FX Gain/Loss."""
        self.ensure_one()
        company = self.company_id or self.env.company
        bank_journal = self.bank_journal_id or self.env['account.journal'].search(
            [('company_id', '=', company.id), ('type', '=', 'bank')], limit=1
        )
        payable_acc = self.partner_id.property_account_payable_id
        remaining_margin = max((self.actual_margin_paid or 0.0) - (self.margin_refund_amount or 0.0), 0.0)
        remaining_fcy = max((self.lc_amount or 0.0) - (self.settled_fcy_amount or 0.0), 0.0)
        if remaining_fcy <= 0:
            raise UserError(_('This LC (%s) has already been fully settled.') % (self.lc_number or self.name))
        implied_rate = (self.lc_amount_company / self.lc_amount) if self.lc_amount else 1.0
        return {
            'type': 'ir.actions.act_window',
            'name': _('Settle LC / Record LTR & FX'),
            'res_model': 'lc.settlement.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_lc_id': self.id,
                'default_lc_fcy_amount': remaining_fcy,
                'default_booked_rate': implied_rate,
                'default_settlement_rate': implied_rate,
                'default_margin_used': remaining_margin,
                'default_bank_journal_id': bank_journal.id if bank_journal else False,
                'default_payable_account_id': payable_acc.id if payable_acc else False,
            },
        }

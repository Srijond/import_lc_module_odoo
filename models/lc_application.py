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

    amendment_ids = fields.One2many('lc.amendment', 'lc_id', string='Amendments')
    shipment_ids = fields.One2many('lc.shipment', 'lc_id', string='Shipments')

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

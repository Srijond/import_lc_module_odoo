from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class LcCustomsClearance(models.Model):
    """Bangladesh Customs Clearance and Bill of Entry (B/E) Assessment."""

    _name = 'lc.customs.clearance'
    _description = 'Customs Clearance & Bill of Entry'
    _inherit = [
        'mail.thread',
        'mail.activity.mixin',
        'lc.sequence.mixin',
        'lc.state.guard.mixin',
    ]
    _order = 'be_date desc, id desc'

    _sequence_code = 'lc.customs'

    shipment_id = fields.Many2one(
        'lc.shipment',
        string='Shipment',
        required=True,
        index=True,
        tracking=True,
        ondelete='restrict',
    )
    lc_id = fields.Many2one(
        'lc.application',
        string='Letter of Credit',
        related='shipment_id.lc_id',
        store=True,
        readonly=True,
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        related='shipment_id.company_id',
        store=True,
        readonly=True,
    )
    cnf_agent_id = fields.Many2one(
        'res.partner',
        string='C&F Agent',
        required=True,
        tracking=True,
    )
    customs_house_id = fields.Many2one(
        'lc.port',
        string='Customs House / Port',
        related='shipment_id.pod_id',
        readonly=True,
    )
    transport_mode = fields.Selection(
        [
            ('sea', 'By Sea'),
            ('air', 'By Air'),
            ('land', 'By Road'),
        ],
        string='Transport Mode',
        compute='_compute_transport_mode',
        store=True,
        readonly=False,
        tracking=True,
        help='Mode of arrival for this shipment (By Sea, By Air, or By Road).',
    )

    # Manifest and Bill of Entry Info
    igm_number = fields.Char(string='IGM Number', tracking=True)
    igm_date = fields.Date(string='IGM Date', tracking=True)
    igm_item_no = fields.Char(string='Line / Item No')

    be_number = fields.Char(
        string='Bill of Entry (B/E) No.',
        required=True,
        index='trigram',
        tracking=True,
    )
    be_date = fields.Date(
        string='Bill of Entry Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )

    # Assessment & Financials
    currency_id = fields.Many2one(
        'res.currency',
        string='Duty Currency',
        default=lambda self: self.env.company.currency_id,
        required=True,
    )
    assessable_value_bdt = fields.Monetary(
        string='Assessable Value (BDT)',
        currency_field='currency_id',
        tracking=True,
        help='Total customs assessment value in BDT.',
    )

    duty_line_ids = fields.One2many(
        'lc.customs.duty.line',
        'clearance_id',
        string='Duty & Tax Breakdown',
        copy=True,
    )
    total_duty_amount = fields.Monetary(
        string='Total Duty & Taxes',
        compute='_compute_total_duty',
        store=True,
        currency_field='currency_id',
        tracking=True,
    )

    # Payment & Release Milestones
    duty_payment_ref = fields.Char(string='Challan / Payment Ref', tracking=True)
    duty_payment_date = fields.Date(string='Duty Payment Date', tracking=True)
    release_order_number = fields.Char(string='Release Order (RO) No', tracking=True)
    release_date = fields.Date(string='Customs Release Date', tracking=True)
    delivery_date = fields.Date(string='Port Out / Delivery Date', tracking=True)

    notes = fields.Text(string='Customs Assessment Remarks')

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('be_submitted', 'B/E Submitted'),
            ('assessed', 'Assessed'),
            ('duty_paid', 'Duty Paid'),
            ('released', 'Customs Released'),
            ('delivered', 'Delivered to Warehouse'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        copy=False,
        tracking=True,
    )

    @api.depends('shipment_id.transport_mode')
    def _compute_transport_mode(self):
        for rec in self:
            if rec.shipment_id and rec.shipment_id.transport_mode:
                rec.transport_mode = rec.shipment_id.transport_mode
            elif not rec.transport_mode:
                rec.transport_mode = 'sea'

    @api.depends('duty_line_ids.amount')
    def _compute_total_duty(self):
        for rec in self:
            rec.total_duty_amount = sum(rec.duty_line_ids.mapped('amount'))

    @api.constrains('shipment_id')
    def _check_shipment_single_clearance(self):
        for rec in self:
            if rec.shipment_id and rec.state != 'cancelled':
                duplicate = self.search_count([
                    ('id', '!=', rec.id),
                    ('shipment_id', '=', rec.shipment_id.id),
                    ('state', '!=', 'cancelled'),
                ])
                if duplicate:
                    raise ValidationError(
                        _('A customs clearance record already exists for shipment %s.') % rec.shipment_id.display_name
                    )

    def action_submit_be(self):
        self._ensure_state('draft', _('submit Bill of Entry'))
        for rec in self:
            if not rec.be_number or not rec.be_date:
                raise UserError(_('Please specify both B/E Number and B/E Date.'))
        self.write({'state': 'be_submitted'})

    def action_mark_assessed(self):
        self._ensure_state(('draft', 'be_submitted'), _('mark assessed'))
        for rec in self:
            if not rec.duty_line_ids and not rec.total_duty_amount:
                # Add default duty categories if empty for convenience
                default_duties = [
                    ('cd', 'Customs Duty (CD)'),
                    ('rd', 'Regulatory Duty (RD)'),
                    ('sd', 'Supplementary Duty (SD)'),
                    ('vat', 'Value Added Tax (VAT)'),
                    ('ait', 'Advance Income Tax (AIT)'),
                    ('at', 'Advance Tax (AT)'),
                ]
                rec.write({
                    'duty_line_ids': [
                        Command.create({'duty_type': dtype, 'name': dname, 'amount': 0.0})
                        for dtype, dname in default_duties
                    ]
                })
        self.write({'state': 'assessed'})

    def action_mark_duty_paid(self):
        self._ensure_state('assessed', _('mark duty paid'))
        for rec in self:
            if not rec.duty_payment_ref:
                raise UserError(_('Please record the Duty Payment Challan / Reference.'))
            if not rec.duty_payment_date:
                rec.duty_payment_date = fields.Date.context_today(rec)
        self.write({'state': 'duty_paid'})

    def action_release(self):
        self._ensure_state('duty_paid', _('mark released'))
        for rec in self:
            vals = {'state': 'released'}
            if not rec.release_date:
                vals['release_date'] = fields.Date.context_today(rec)
            rec.write(vals)
            # Notify / progress shipment
            if rec.shipment_id.state in ('arrived', 'in_transit'):
                rec.shipment_id.write({'state': 'cleared'})

    def action_deliver(self):
        self._ensure_state('released', _('mark delivered'))
        for rec in self:
            vals = {'state': 'delivered'}
            if not rec.delivery_date:
                vals['delivery_date'] = fields.Date.context_today(rec)
            rec.write(vals)

    def action_cancel(self):
        self._ensure_state(('draft', 'be_submitted', 'assessed'), _('cancel'))
        self.write({'state': 'cancelled'})

    def action_reset_draft(self):
        self._ensure_state('cancelled', _('reset to draft'))
        self.write({'state': 'draft'})


class LcCustomsDutyLine(models.Model):
    """Line items for Customs duty, taxes and surcharges."""

    _name = 'lc.customs.duty.line'
    _description = 'Customs Duty & Tax Line'
    _order = 'sequence, id'

    clearance_id = fields.Many2one(
        'lc.customs.clearance',
        string='Customs Clearance',
        required=True,
        ondelete='cascade',
        index=True,
    )
    sequence = fields.Integer(default=10)
    duty_type = fields.Selection(
        [
            ('cd', 'Customs Duty (CD)'),
            ('rd', 'Regulatory Duty (RD)'),
            ('sd', 'Supplementary Duty (SD)'),
            ('vat', 'VAT'),
            ('ait', 'Advance Income Tax (AIT)'),
            ('at', 'Advance Tax (AT)'),
            ('dfat', 'DFAT / Surcharge'),
            ('fine', 'Customs Fine / Penalty'),
            ('other', 'Other Port / Customs Charge'),
        ],
        string='Duty / Tax Type',
        required=True,
        default='cd',
    )
    name = fields.Char(string='Description', required=True)
    rate_percent = fields.Float(string='Rate (%)')
    amount = fields.Monetary(
        string='Assessed Amount',
        required=True,
        currency_field='currency_id',
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='clearance_id.currency_id',
        readonly=True,
    )
    is_recoverable = fields.Boolean(
        string='Recoverable VAT/AIT',
        help='Check if this tax component can be adjusted in VAT returns (e.g., Input VAT, AIT).',
    )

    @api.onchange('duty_type')
    def _onchange_duty_type(self):
        for line in self:
            if line.duty_type and not line.name:
                type_labels = dict(line._fields['duty_type'].selection)
                line.name = type_labels.get(line.duty_type)
            if line.duty_type in ('vat', 'ait', 'at'):
                line.is_recoverable = True

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class LcAmendment(models.Model):
    """Non-destructive LC Amendment audit trail (preserves original LC history)."""

    _name = 'lc.amendment'
    _description = 'LC Amendment'
    _inherit = [
        'mail.thread',
        'mail.activity.mixin',
        'lc.sequence.mixin',
        'lc.state.guard.mixin',
    ]
    _order = 'amendment_date desc, id desc'

    _sequence_code = 'lc.amendment'

    lc_id = fields.Many2one(
        'lc.application',
        string='Letter of Credit',
        required=True,
        ondelete='cascade',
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
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='lc_id.currency_id',
        readonly=True,
    )
    amendment_date = fields.Date(
        string='Amendment Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    amendment_type = fields.Selection(
        [
            ('expiry_date', 'LC Expiry Date'),
            ('latest_shipment_date', 'Latest Shipment Date'),
            ('lc_amount', 'LC Amount'),
            ('other', 'Terms / Conditions'),
        ],
        string='Amendment Type',
        required=True,
        default='expiry_date',
        tracking=True,
    )

    old_date = fields.Date(string='Previous Date', readonly=True)
    new_date = fields.Date(string='New Date', tracking=True)
    old_amount = fields.Monetary(string='Previous Amount', currency_field='currency_id', readonly=True)
    new_amount = fields.Monetary(string='New Amount', currency_field='currency_id', tracking=True)
    old_terms = fields.Text(string='Previous Terms', readonly=True)
    new_terms = fields.Text(string='New Terms', tracking=True)

    old_value_display = fields.Char(
        string='Old Value',
        compute='_compute_value_displays',
        store=True,
    )
    new_value_display = fields.Char(
        string='New Value',
        compute='_compute_value_displays',
        store=True,
    )

    bank_ref = fields.Char(string='Bank Amendment Ref.', tracking=True)
    amendment_charge = fields.Monetary(
        string='Amendment Charge',
        currency_field='company_currency_id',
        tracking=True,
    )
    reason = fields.Text(string='Reason for Amendment', required=True, tracking=True)

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('approved', 'Approved'),
            ('applied', 'Applied to LC'),
            ('rejected', 'Rejected'),
        ],
        string='Status',
        default='draft',
        required=True,
        copy=False,
        tracking=True,
    )

    @api.model
    def _get_amendment_handlers(self):
        """OCP mapping from amendment_type to LC field and typed amendment storage fields."""
        return {
            'expiry_date': {
                'lc_field': 'expiry_date',
                'old_field': 'old_date',
                'new_field': 'new_date',
                'kind': 'date',
            },
            'latest_shipment_date': {
                'lc_field': 'latest_shipment_date',
                'old_field': 'old_date',
                'new_field': 'new_date',
                'kind': 'date',
            },
            'lc_amount': {
                'lc_field': 'lc_amount',
                'old_field': 'old_amount',
                'new_field': 'new_amount',
                'kind': 'amount',
            },
            'other': {
                'lc_field': 'notes',
                'old_field': 'old_terms',
                'new_field': 'new_terms',
                'kind': 'text',
            },
        }

    def _format_handler_value(self, kind, value):
        if not value and value != 0:
            return ''
        if kind == 'amount':
            symbol = self.currency_id.symbol or ''
            return f'{symbol} {value:,.2f}'.strip()
        if kind == 'date':
            return fields.Date.to_string(value)
        return str(value)

    @api.depends('amendment_type', 'old_date', 'new_date', 'old_amount', 'new_amount', 'old_terms', 'new_terms', 'currency_id')
    def _compute_value_displays(self):
        handlers = self._get_amendment_handlers()
        for rec in self:
            handler = handlers.get(rec.amendment_type)
            if not handler:
                rec.old_value_display = ''
                rec.new_value_display = ''
                continue
            rec.old_value_display = rec._format_handler_value(handler['kind'], rec[handler['old_field']])
            rec.new_value_display = rec._format_handler_value(handler['kind'], rec[handler['new_field']])

    @api.onchange('lc_id', 'amendment_type')
    def _onchange_capture_old_value(self):
        handlers = self._get_amendment_handlers()
        for rec in self:
            if not rec.lc_id or rec.state != 'draft':
                continue
            handler = handlers.get(rec.amendment_type)
            if handler:
                rec[handler['old_field']] = rec.lc_id[handler['lc_field']]

    @api.constrains('amendment_charge', 'amendment_type', 'new_amount')
    def _check_amendment_values(self):
        for rec in self:
            if rec.amendment_charge < 0:
                raise ValidationError(_('Amendment charge cannot be negative.'))
            if rec.amendment_type == 'lc_amount' and rec.new_amount <= 0:
                raise ValidationError(_('New LC amount must be greater than zero.'))

    @api.model_create_multi
    def create(self, vals_list):
        handlers = self._get_amendment_handlers()
        for vals in vals_list:
            lc_id = vals.get('lc_id')
            amend_type = vals.get('amendment_type', 'expiry_date')
            handler = handlers.get(amend_type)
            if lc_id and handler and handler['old_field'] not in vals:
                lc = self.env['lc.application'].browse(lc_id)
                vals[handler['old_field']] = lc[handler['lc_field']]
        return super().create(vals_list)

    def action_approve(self):
        self._ensure_state('draft', _('approve'))
        handlers = self._get_amendment_handlers()
        for rec in self:
            handler = handlers[rec.amendment_type]
            if not rec[handler['new_field']]:
                raise UserError(_('Please specify the new amended value before approving.'))
        self.write({'state': 'approved'})

    def action_apply(self):
        self._ensure_state('approved', _('apply'))
        handlers = self._get_amendment_handlers()
        for rec in self:
            if rec.lc_id.state not in ('opened', 'partial_shipped'):
                raise UserError(
                    _('Amendments can only be applied to Opened or Partially Shipped LCs.')
                )
            handler = handlers[rec.amendment_type]
            old_val = rec.lc_id[handler['lc_field']]
            new_val = rec[handler['new_field']]
            rec.write({handler['old_field']: old_val})
            rec.lc_id.write({handler['lc_field']: new_val})
            rec.lc_id.message_post(
                body=_(
                    'Applied Amendment %(amd)s (%(type)s): %(old)s → %(new)s. Reason: %(reason)s'
                )
                % {
                    'amd': rec.name,
                    'type': dict(rec._fields['amendment_type'].selection).get(rec.amendment_type),
                    'old': rec._format_handler_value(handler['kind'], old_val) or '-',
                    'new': rec._format_handler_value(handler['kind'], new_val) or '-',
                    'reason': rec.reason,
                }
            )
            rec.state = 'applied'

    def action_reject(self):
        self._ensure_state(('draft', 'approved'), _('reject'))
        self.write({'state': 'rejected'})

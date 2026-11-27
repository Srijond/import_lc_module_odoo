from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class LcIndent(models.Model):
    """Local indentor import offer (optional pre-PI procurement step)."""

    _name = 'lc.indent'
    _description = 'Import Indent'
    _inherit = [
        'mail.thread',
        'mail.activity.mixin',
        'lc.sequence.mixin',
        'lc.company.currency.mixin',
        'lc.state.guard.mixin',
    ]
    _order = 'indent_date desc, id desc'

    _sequence_code = 'lc.indent'

    indent_ref = fields.Char(string='Indentor Reference', copy=False, tracking=True)
    indentor_id = fields.Many2one(
        'res.partner',
        string='Local Indentor',
        required=True,
        tracking=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Foreign Supplier',
        required=True,
        tracking=True,
    )
    indent_date = fields.Date(
        string='Indent Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    validity_date = fields.Date(string='Validity Date', tracking=True)
    incoterm_id = fields.Many2one('account.incoterms', string='Incoterm')
    payment_term_id = fields.Many2one('account.payment.term', string='Payment Terms')
    notes = fields.Text(string='Terms & Notes')

    line_ids = fields.One2many('lc.indent.line', 'indent_id', string='Indent Lines', copy=True)
    amount_total = fields.Monetary(
        string='Total Amount',
        compute='_compute_amount_total',
        store=True,
        currency_field='currency_id',
        tracking=True,
    )
    pi_ids = fields.One2many('lc.proforma.invoice', 'indent_id', string='Proforma Invoices')
    pi_count = fields.Integer(string='PI Count', compute='_compute_pi_count')

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('pi_created', 'PI Created'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        copy=False,
        tracking=True,
    )

    @api.depends('line_ids.price_subtotal')
    def _compute_amount_total(self):
        for rec in self:
            rec.amount_total = sum(rec.line_ids.mapped('price_subtotal'))

    @api.depends('pi_ids')
    def _compute_pi_count(self):
        for rec in self:
            rec.pi_count = len(rec.pi_ids)

    @api.constrains('indent_date', 'validity_date')
    def _check_dates(self):
        for rec in self:
            if rec.validity_date and rec.indent_date and rec.validity_date < rec.indent_date:
                raise ValidationError(_('Validity date cannot be earlier than Indent date.'))

    def action_confirm(self):
        self._ensure_state('draft', _('confirm'))
        for rec in self:
            if not rec.line_ids:
                raise UserError(_('Add at least one product line before confirming the Indent.'))
        self.write({'state': 'confirmed'})

    def action_create_pi(self):
        self._ensure_state(('confirmed', 'pi_created'), _('create a Proforma Invoice'))
        self.ensure_one()
        pi = self.env['lc.proforma.invoice'].create(self._prepare_pi_vals())
        self.write({'state': 'pi_created'})
        return {
            'type': 'ir.actions.act_window',
            'name': _('Proforma Invoice'),
            'res_model': 'lc.proforma.invoice',
            'res_id': pi.id,
            'view_mode': 'form',
        }

    def _prepare_pi_vals(self):
        """Hook method for creating a PI from this Indent (OCP extension point)."""
        self.ensure_one()
        return {
            'indent_id': self.id,
            'partner_id': self.partner_id.id,
            'currency_id': self.currency_id.id,
            'company_id': self.company_id.id,
            'incoterm_id': self.incoterm_id.id,
            'payment_term_id': self.payment_term_id.id,
            'notes': self.notes,
            'line_ids': [
                Command.create(line._prepare_base_line_vals())
                for line in self.line_ids
            ],
        }

    def action_cancel(self):
        self._ensure_state(('draft', 'confirmed'), _('cancel'))
        self.write({'state': 'cancelled'})

    def action_reset_draft(self):
        self._ensure_state('cancelled', _('reset to draft'))
        self.write({'state': 'draft'})

    def action_view_pis(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Proforma Invoices'),
            'res_model': 'lc.proforma.invoice',
            'view_mode': 'list,form',
            'domain': [('indent_id', '=', self.id)],
            'context': {'default_indent_id': self.id, 'default_partner_id': self.partner_id.id},
        }


class LcIndentLine(models.Model):
    _name = 'lc.indent.line'
    _description = 'Import Indent Line'
    _inherit = ['lc.trade.line.mixin']

    indent_id = fields.Many2one(
        'lc.indent',
        string='Indent',
        required=True,
        ondelete='cascade',
        index=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='indent_id.currency_id',
        store=True,
        readonly=True,
    )

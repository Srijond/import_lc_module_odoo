from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class LcProformaInvoice(models.Model):
    """Foreign supplier Proforma Invoice (proposed trade terms, distinct from PO and LC)."""

    _name = 'lc.proforma.invoice'
    _description = 'Proforma Invoice'
    _inherit = [
        'mail.thread',
        'mail.activity.mixin',
        'lc.sequence.mixin',
        'lc.company.currency.mixin',
        'lc.state.guard.mixin',
    ]
    _order = 'pi_date desc, id desc'

    _sequence_code = 'lc.proforma.invoice'

    pi_number = fields.Char(
        string='Supplier PI No.',
        copy=False,
        index='trigram',
        tracking=True,
    )
    indent_id = fields.Many2one(
        'lc.indent',
        string='Source Indent',
        ondelete='set null',
        tracking=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Foreign Supplier',
        required=True,
        tracking=True,
    )
    pi_date = fields.Date(
        string='PI Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    validity_date = fields.Date(string='Validity Date', tracking=True)
    incoterm_id = fields.Many2one('account.incoterms', string='Incoterm', tracking=True)
    payment_term_id = fields.Many2one('account.payment.term', string='Payment Terms', tracking=True)
    pol_id = fields.Many2one('lc.port', string='Port of Loading')
    pod_id = fields.Many2one('lc.port', string='Port of Discharge')
    notes = fields.Text(string='Terms & Remarks')

    line_ids = fields.One2many(
        'lc.proforma.invoice.line',
        'pi_id',
        string='PI Lines',
        copy=True,
    )
    amount_total = fields.Monetary(
        string='PI Total',
        compute='_compute_amount_total',
        store=True,
        currency_field='currency_id',
        tracking=True,
    )
    amount_total_company = fields.Monetary(
        string='Total (Company Currency)',
        compute='_compute_amount_total_company',
        store=True,
        currency_field='company_currency_id',
    )

    purchase_order_ids = fields.One2many(
        'purchase.order',
        'lc_pi_id',
        string='Purchase Orders',
    )
    purchase_order_count = fields.Integer(
        string='PO Count',
        compute='_compute_purchase_order_count',
    )
    lc_ids = fields.Many2many(
        'lc.application',
        'lc_application_pi_rel',
        'pi_id',
        'lc_id',
        string='Letters of Credit',
    )
    lc_count = fields.Integer(string='LC Count', compute='_compute_lc_count')

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('po_created', 'PO Created'),
            ('lc_opened', 'LC Opened'),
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

    @api.depends('amount_total', 'currency_id', 'company_id', 'pi_date')
    def _compute_amount_total_company(self):
        for rec in self:
            rec.amount_total_company = rec._convert_to_company_currency(
                rec.amount_total,
                date=rec.pi_date,
            )

    @api.depends('purchase_order_ids')
    def _compute_purchase_order_count(self):
        for rec in self:
            rec.purchase_order_count = len(rec.purchase_order_ids)

    @api.depends('lc_ids')
    def _compute_lc_count(self):
        for rec in self:
            rec.lc_count = len(rec.lc_ids)

    @api.constrains('pi_date', 'validity_date')
    def _check_dates(self):
        for rec in self:
            if rec.validity_date and rec.pi_date and rec.validity_date < rec.pi_date:
                raise ValidationError(_('Validity date cannot be earlier than PI date.'))

    def action_confirm(self):
        self._ensure_state('draft', _('confirm'))
        for rec in self:
            if not rec.pi_number:
                raise UserError(_('Please enter the Supplier PI No. before confirming.'))
            if not rec.line_ids:
                raise UserError(_('Add at least one product line before confirming the PI.'))
        self.write({'state': 'confirmed'})

    def action_create_purchase_order(self):
        self._ensure_state(('confirmed', 'po_created', 'lc_opened'), _('create a Purchase Order'))
        self.ensure_one()
        po = self.env['purchase.order'].create(self._prepare_purchase_order_vals())
        if self.state == 'confirmed':
            self.write({'state': 'po_created'})
        return {
            'type': 'ir.actions.act_window',
            'name': _('Purchase Order'),
            'res_model': 'purchase.order',
            'res_id': po.id,
            'view_mode': 'form',
        }

    def _prepare_purchase_order_vals(self):
        """Hook method preparing PO values from PI (OCP extension point)."""
        self.ensure_one()
        return {
            'partner_id': self.partner_id.id,
            'partner_ref': self.pi_number,
            'origin': self.name,
            'currency_id': self.currency_id.id,
            'company_id': self.company_id.id,
            'incoterm_id': self.incoterm_id.id,
            'payment_term_id': self.payment_term_id.id,
            'lc_indent_id': self.indent_id.id,
            'lc_pi_id': self.id,
            'order_line': [
                Command.create(line._prepare_purchase_line_vals())
                for line in self.line_ids
            ],
        }

    def action_create_lc(self):
        self._ensure_state(('confirmed', 'po_created', 'lc_opened'), _('apply for an LC'))
        self.ensure_one()
        lc = self.env['lc.application'].create(self._prepare_lc_vals())
        return {
            'type': 'ir.actions.act_window',
            'name': _('Letter of Credit'),
            'res_model': 'lc.application',
            'res_id': lc.id,
            'view_mode': 'form',
        }

    def _prepare_lc_vals(self):
        """Hook method preparing LC Application values from PI."""
        self.ensure_one()
        default_lc_type = self.env['lc.type'].search([], limit=1)
        if not default_lc_type:
            raise UserError(_('Please configure at least one LC Type before applying for an LC.'))
        return {
            'partner_id': self.partner_id.id,
            'issuing_bank_id': self.partner_id.default_issuing_bank_id.id,
            'lc_type_id': default_lc_type.id,
            'currency_id': self.currency_id.id,
            'company_id': self.company_id.id,
            'lc_amount': self.amount_total,
            'incoterm_id': self.incoterm_id.id,
            'pol_id': self.pol_id.id,
            'pod_id': self.pod_id.id,
            'pi_ids': [Command.link(self.id)],
            'purchase_order_ids': [Command.set(self.purchase_order_ids.ids)],
        }

    def action_cancel(self):
        self._ensure_state(('draft', 'confirmed', 'po_created'), _('cancel'))
        self.write({'state': 'cancelled'})

    def action_reset_draft(self):
        self._ensure_state('cancelled', _('reset to draft'))
        self.write({'state': 'draft'})

    def action_view_purchase_orders(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Purchase Orders'),
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('lc_pi_id', '=', self.id)],
            'context': {'default_lc_pi_id': self.id, 'default_partner_id': self.partner_id.id},
        }

    def action_view_lcs(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Letters of Credit'),
            'res_model': 'lc.application',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.lc_ids.ids)],
        }


class LcProformaInvoiceLine(models.Model):
    _name = 'lc.proforma.invoice.line'
    _description = 'Proforma Invoice Line'
    _inherit = ['lc.trade.line.mixin']

    pi_id = fields.Many2one(
        'lc.proforma.invoice',
        string='Proforma Invoice',
        required=True,
        ondelete='cascade',
        index=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='pi_id.currency_id',
        store=True,
        readonly=True,
    )
    hs_code = fields.Char(string='HS Code')

    def _prepare_purchase_line_vals(self):
        self.ensure_one()
        vals = self._prepare_base_line_vals()
        return {
            'product_id': vals['product_id'],
            'name': vals['name'],
            'uom_id': vals['uom_id'],
            'product_qty': vals['product_qty'],
            'price_unit': vals['price_unit'],
        }

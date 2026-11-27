from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class LcSequenceMixin(models.AbstractModel):
    """Reusable mixin for sequence-based document references."""

    _name = 'lc.sequence.mixin'
    _description = 'LC Sequence Mixin'

    _sequence_code = None

    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        index='trigram',
        default=lambda self: _('New'),
    )

    @api.model_create_multi
    def create(self, vals_list):
        if self._sequence_code:
            new_label = _('New')
            for vals in vals_list:
                if not vals.get('name') or vals.get('name') == new_label:
                    company_id = vals.get('company_id') or self.env.company.id
                    vals['name'] = (
                        self.env['ir.sequence']
                        .with_company(company_id)
                        .next_by_code(self._sequence_code)
                        or new_label
                    )
        return super().create(vals_list)


class LcCompanyCurrencyMixin(models.AbstractModel):
    """Reusable mixin providing company, transaction currency, and conversion helpers."""

    _name = 'lc.company.currency.mixin'
    _description = 'LC Company and Currency Mixin'

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        index=True,
        default=lambda self: self.env.company,
    )
    company_currency_id = fields.Many2one(
        'res.currency',
        string='Company Currency',
        related='company_id.currency_id',
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        required=True,
        default=lambda self: self.env.company.currency_id,
    )

    def _convert_to_company_currency(self, amount, date=None):
        """Convert an amount from record currency to company currency."""
        self.ensure_one()
        if not amount:
            return 0.0
        target_currency = self.company_currency_id
        if not self.currency_id or not target_currency or self.currency_id == target_currency:
            return amount
        return self.currency_id._convert(
            amount,
            target_currency,
            self.company_id,
            date or fields.Date.context_today(self),
        )


class LcStateGuardMixin(models.AbstractModel):
    """Reusable helper for explicit workflow state preconditions."""

    _name = 'lc.state.guard.mixin'
    _description = 'LC State Guard Mixin'

    def _ensure_state(self, allowed_states, action_label):
        """Raise UserError if any record is outside allowed_states."""
        if isinstance(allowed_states, str):
            allowed_states = (allowed_states,)
        invalid = self.filtered(lambda r: r.state not in allowed_states)
        if invalid:
            names = ', '.join(invalid.mapped('display_name'))
            raise UserError(
                _('Cannot %(action)s for %(records)s in their current state.')
                % {'action': action_label, 'records': names}
            )


class LcTradeLineMixin(models.AbstractModel):
    """Shared product/quantity/price line structure for Indent, PI, and Shipment lines."""

    _name = 'lc.trade.line.mixin'
    _description = 'LC Trade Document Line Mixin'
    _order = 'sequence, id'

    sequence = fields.Integer(string='Sequence', default=10)
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True,
        domain=[('purchase_ok', '=', True)],
        ondelete='restrict',
    )
    name = fields.Text(
        string='Description',
        compute='_compute_product_defaults',
        store=True,
        readonly=False,
    )
    uom_id = fields.Many2one(
        'uom.uom',
        string='Unit',
        compute='_compute_product_defaults',
        store=True,
        readonly=False,
        required=True,
        ondelete='restrict',
    )
    product_qty = fields.Float(
        string='Quantity',
        digits='Product Unit',
        required=True,
        default=1.0,
    )
    price_unit = fields.Float(
        string='Unit Price',
        digits='Product Price',
        required=True,
        default=0.0,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        readonly=True,
    )
    price_subtotal = fields.Monetary(
        string='Subtotal',
        compute='_compute_price_subtotal',
        store=True,
        currency_field='currency_id',
    )

    @api.depends('product_id')
    def _compute_product_defaults(self):
        for line in self:
            if line.product_id:
                if not line.name:
                    line.name = line.product_id.display_name
                if not line.uom_id:
                    line.uom_id = line.product_id.uom_id

    @api.depends('product_qty', 'price_unit')
    def _compute_price_subtotal(self):
        for line in self:
            line.price_subtotal = line.product_qty * line.price_unit

    @api.constrains('product_qty', 'price_unit')
    def _check_positive_qty_and_price(self):
        for line in self:
            if line.product_qty <= 0:
                raise ValidationError(_('Line quantity must be greater than zero.'))
            if line.price_unit < 0:
                raise ValidationError(_('Line unit price cannot be negative.'))

    def _prepare_base_line_vals(self):
        """Return portable field dict for copying lines across trade documents."""
        self.ensure_one()
        return {
            'sequence': self.sequence,
            'product_id': self.product_id.id,
            'name': self.name or self.product_id.display_name,
            'uom_id': self.uom_id.id,
            'product_qty': self.product_qty,
            'price_unit': self.price_unit,
        }

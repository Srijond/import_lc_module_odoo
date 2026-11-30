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
    non_recoverable_duty_amount = fields.Monetary(
        string='Non-Recoverable Duty (Cost)',
        compute='_compute_total_duty',
        store=True,
        currency_field='currency_id',
        help='CD, RD, SD and other non-recoverable duties added to Inventory Landed Cost.',
    )
    recoverable_vat_amount = fields.Monetary(
        string='Recoverable VAT / AT (Asset)',
        compute='_compute_total_duty',
        store=True,
        currency_field='currency_id',
        help='Input VAT / Advance Tax posted to VAT Receivable (excluded from inventory cost).',
    )
    recoverable_ait_amount = fields.Monetary(
        string='Recoverable AIT (Asset)',
        compute='_compute_total_duty',
        store=True,
        currency_field='currency_id',
        help='Advance Income Tax posted to AIT Receivable (excluded from inventory cost).',
    )
    bank_journal_id = fields.Many2one(
        'account.journal',
        string='Duty Payment Bank Journal',
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]",
    )
    vat_ait_move_id = fields.Many2one(
        'account.move',
        string='VAT & AIT Journal Entry',
        readonly=True,
        copy=False,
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

    @api.depends('duty_line_ids.amount', 'duty_line_ids.is_recoverable', 'duty_line_ids.duty_type')
    def _compute_total_duty(self):
        for rec in self:
            lines = rec.duty_line_ids
            rec.total_duty_amount = sum(lines.mapped('amount'))
            rec.non_recoverable_duty_amount = sum(lines.filtered(lambda l: not l.is_recoverable).mapped('amount'))
            rec.recoverable_ait_amount = sum(
                lines.filtered(lambda l: l.is_recoverable and l.duty_type == 'ait').mapped('amount')
            )
            rec.recoverable_vat_amount = sum(
                lines.filtered(lambda l: l.is_recoverable and l.duty_type != 'ait').mapped('amount')
            )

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
                        Command.create({
                            'duty_type': dtype,
                            'name': dname,
                            'amount': 0.0,
                            'is_recoverable': dtype in ('vat', 'ait', 'at'),
                        })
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

    def action_post_vat_ait_entry(self):
        """Post Recoverable Import VAT and AIT to Current Asset accounts (excluded from Inventory Cost)."""
        self.ensure_one()
        if self.vat_ait_move_id and self.vat_ait_move_id.state == 'posted':
            raise UserError(_('VAT & AIT Journal Entry (%s) is already posted.') % self.vat_ait_move_id.name)
        vat_amt = round(self.recoverable_vat_amount or 0.0, 2)
        ait_amt = round(self.recoverable_ait_amount or 0.0, 2)
        total = round(vat_amt + ait_amt, 2)
        if total <= 0:
            raise UserError(_('No recoverable VAT or AIT amount found on this Customs Clearance.'))

        company = self.company_id or self.env.company
        if vat_amt > 0 and not company.lc_vat_receivable_account_id:
            raise UserError(_('Please configure Input VAT Receivable Account in Import & LC Settings (or click Auto-Setup LC Accounts).'))
        if ait_amt > 0 and not company.lc_ait_receivable_account_id:
            raise UserError(_('Please configure Advance Income Tax (AIT) Account in Import & LC Settings (or click Auto-Setup LC Accounts).'))

        bank_journal = self.bank_journal_id or self.env['account.journal'].search(
            [('company_id', '=', company.id), ('type', '=', 'bank')], limit=1
        )
        if not bank_journal or not bank_journal.default_account_id:
            raise UserError(_('Please select a Duty Payment Bank Journal with a default account.'))

        misc_journal = company.lc_default_journal_id or bank_journal
        line_vals = []
        if vat_amt > 0:
            line_vals.append((0, 0, {
                'name': _('Import Input VAT (B/E %s)') % (self.be_number or self.name),
                'account_id': company.lc_vat_receivable_account_id.id,
                'debit': vat_amt,
                'credit': 0.0,
            }))
        if ait_amt > 0:
            line_vals.append((0, 0, {
                'name': _('Import Advance Income Tax / AIT (B/E %s)') % (self.be_number or self.name),
                'account_id': company.lc_ait_receivable_account_id.id,
                'debit': ait_amt,
                'credit': 0.0,
            }))
        line_vals.append((0, 0, {
            'name': _('Customs VAT/AIT Payment (Challan %s)') % (self.duty_payment_ref or self.be_number or self.name),
            'account_id': bank_journal.default_account_id.id,
            'debit': 0.0,
            'credit': total,
        }))

        move = self.env['account.move'].create({
            'move_type': 'entry',
            'date': self.duty_payment_date or self.be_date or fields.Date.context_today(self),
            'journal_id': misc_journal.id,
            'ref': _('Import VAT & AIT - B/E %s') % (self.be_number or self.name),
            'lc_id': self.lc_id.id,
            'lc_shipment_id': self.shipment_id.id,
            'import_cost_type': 'duty',
            'line_ids': line_vals,
        })
        move.action_post()
        self.vat_ait_move_id = move.id
        self.message_post(
            body=_('Posted Recoverable VAT & AIT Entry <b>%s</b> (VAT: %s, AIT: %s BDT).')
            % (move.name, vat_amt, ait_amt)
        )
        return True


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

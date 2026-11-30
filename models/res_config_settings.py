from odoo import _, api, fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    lc_margin_account_id = fields.Many2one(
        'account.account',
        string='LC Margin Deposit Account',
        domain="[('account_type', 'in', ('asset_current', 'asset_prepayments', 'asset_non_current'))]",
    )
    lc_bank_charges_account_id = fields.Many2one(
        'account.account',
        string='LC Bank Charges Account',
        domain="[('account_type', 'in', ('expense', 'expense_direct_cost', 'expense_other'))]",
    )
    lc_ltr_loan_account_id = fields.Many2one(
        'account.account',
        string='LTR / UPAS Loan Account',
        domain="[('account_type', 'in', ('liability_current', 'liability_non_current'))]",
    )
    lc_vat_receivable_account_id = fields.Many2one(
        'account.account',
        string='Input VAT Receivable Account',
        domain="[('account_type', 'in', ('asset_current', 'asset_prepayments'))]",
    )
    lc_ait_receivable_account_id = fields.Many2one(
        'account.account',
        string='Advance Income Tax (AIT) Account',
        domain="[('account_type', 'in', ('asset_current', 'asset_prepayments'))]",
    )
    lc_clearing_account_id = fields.Many2one(
        'account.account',
        string='LC Landed Cost Clearing Account',
        domain="[('account_type', 'in', ('asset_current', 'liability_current'))]",
    )
    lc_default_journal_id = fields.Many2one(
        'account.journal',
        string='LC Miscellaneous Journal',
        domain="[('type', '=', 'general'), ('company_id', '=', id)]",
    )


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    lc_menu_layout = fields.Selection(
        [
            ('left_drawer', 'Left Sidebar Drawer'),
            ('top_bar', 'Top Navigation Bar'),
        ],
        string='Navigation Menu Layout',
        config_parameter='lc_flow.menu_layout',
        default='left_drawer',
        help='Choose between a Left Sidebar Drawer or the standard Top Navigation Bar.',
    )
    lc_chatter_default_hidden = fields.Boolean(
        string='Hide Chatter Panel by Default',
        config_parameter='lc_flow.chatter_default_hidden',
        default=True,
        help='When enabled, form views open in full width with the chatter collapsed behind a slide-out arrow.',
    )
    lc_mismatch_policy = fields.Selection(
        [
            ('warn', 'Warning & Discrepancy Note (Allow Progression)'),
            ('block', 'Strict Block (Require LC Manager Approval)'),
        ],
        string='CI / PL / BL Mismatch Policy',
        config_parameter='lc_flow.mismatch_policy',
        default='warn',
        help='Controls how shipments with Quantity or Unit Cost mismatches between PI, CI, PL, and BL are handled.',
    )

    lc_margin_account_id = fields.Many2one(
        related='company_id.lc_margin_account_id',
        readonly=False,
    )
    lc_bank_charges_account_id = fields.Many2one(
        related='company_id.lc_bank_charges_account_id',
        readonly=False,
    )
    lc_ltr_loan_account_id = fields.Many2one(
        related='company_id.lc_ltr_loan_account_id',
        readonly=False,
    )
    lc_vat_receivable_account_id = fields.Many2one(
        related='company_id.lc_vat_receivable_account_id',
        readonly=False,
    )
    lc_ait_receivable_account_id = fields.Many2one(
        related='company_id.lc_ait_receivable_account_id',
        readonly=False,
    )
    lc_clearing_account_id = fields.Many2one(
        related='company_id.lc_clearing_account_id',
        readonly=False,
    )
    lc_default_journal_id = fields.Many2one(
        related='company_id.lc_default_journal_id',
        readonly=False,
    )

    def action_auto_setup_lc_accounts(self):
        """Find or create standard Bangladesh Import & LC accounts for the active company."""
        self.ensure_one()
        company = self.company_id or self.env.company
        Account = self.env['account.account'].with_company(company)
        Journal = self.env['account.journal'].with_company(company)

        specs = [
            ('lc_margin_account_id', '114100', 'LC Margin Deposit', 'asset_current'),
            ('lc_vat_receivable_account_id', '114200', 'Input VAT Receivable (Import)', 'asset_current'),
            ('lc_ait_receivable_account_id', '114300', 'Advance Income Tax (AIT - Import)', 'asset_current'),
            ('lc_clearing_account_id', '114400', 'LC Landed Cost Clearing', 'asset_current'),
            ('lc_ltr_loan_account_id', '214100', 'LTR / UPAS Bank Loan', 'liability_current'),
            ('lc_bank_charges_account_id', '614100', 'LC Bank Charges & Commission', 'expense'),
        ]
        vals = {}
        for field_name, code_prefix, name, acc_type in specs:
            if getattr(company, field_name):
                continue
            existing = Account.search([
                ('company_ids', 'in', company.id),
                '|', ('name', '=', name), ('code', '=like', f'{code_prefix}%'),
            ], limit=1)
            if not existing:
                # Find free code if prefix already taken
                code = code_prefix
                suffix = 1
                while Account.search([('company_ids', 'in', company.id), ('code', '=', code)], limit=1):
                    code = f'{code_prefix[:5]}{suffix}'
                    suffix += 1
                existing = Account.create({
                    'name': name,
                    'code': code,
                    'account_type': acc_type,
                    'company_ids': [(4, company.id)],
                })
            vals[field_name] = existing.id

        if not company.lc_default_journal_id:
            journal = Journal.search([
                ('company_id', '=', company.id),
                ('type', '=', 'general'),
            ], limit=1)
            if journal:
                vals['lc_default_journal_id'] = journal.id

        if vals:
            company.write(vals)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('LC Accounts Configured'),
                'message': _('Default LC accounting accounts and journal have been linked for %s.') % company.name,
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            },
        }

    def execute(self):
        res = super().execute()
        if self.env.context.get('module') == 'lc_flow':
            return {'type': 'ir.actions.client', 'tag': 'reload'}
        return res

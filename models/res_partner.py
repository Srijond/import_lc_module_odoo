from odoo import api, fields, models

PARTY_TYPE_SELECTION = [
    ('vendor', 'Foreign Supplier / Vendor'),
    ('bank', 'Bank'),
    ('cnf_agent', 'C&F Agent'),
    ('indentor', 'Local Indentor'),
    ('shipping', 'Shipping Line / Forwarder'),
    ('insurance', 'Insurance Company'),
    ('customer', 'Customer / Buyer'),
    ('other', 'Other'),
]

VENDOR_PARTY_TYPES = {'vendor', 'bank', 'cnf_agent', 'indentor', 'shipping', 'insurance'}


class ResPartner(models.Model):
    _inherit = 'res.partner'

    party_type = fields.Selection(
        PARTY_TYPE_SELECTION,
        string='Party Type',
        index=True,
        tracking=True,
        help='Automatically assigned from the menu/context used to create this party.',
    )
    default_issuing_bank_id = fields.Many2one(
        'res.partner',
        string='Default Issuing Bank',
        domain="['|', ('party_type', '=', 'bank'), ('party_type', '=', False)]",
        tracking=True,
        help='Default commercial bank auto-selected when creating an LC for this vendor.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        default_type = self.env.context.get('default_party_type')
        for vals in vals_list:
            ptype = vals.get('party_type') or default_type
            if ptype and not vals.get('party_type'):
                vals['party_type'] = ptype
            if ptype in VENDOR_PARTY_TYPES and not vals.get('supplier_rank'):
                vals['supplier_rank'] = 1
            elif ptype == 'customer' and not vals.get('customer_rank'):
                vals['customer_rank'] = 1
        return super().create(vals_list)

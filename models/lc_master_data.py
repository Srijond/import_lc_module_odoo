from odoo import fields, models


class LcPort(models.Model):
    """Configurable Sea, Air, and Land Ports for Import Shipments."""

    _name = 'lc.port'
    _description = 'Import Port'
    _order = 'name'

    name = fields.Char(string='Port Name', required=True)
    code = fields.Char(string='Port Code', required=True, index=True)
    port_type = fields.Selection(
        [
            ('sea', 'Sea Port'),
            ('air', 'Air Port'),
            ('land', 'Land Port / ICD'),
        ],
        string='Port Type',
        required=True,
        default='sea',
    )
    country_id = fields.Many2one('res.country', string='Country')
    active = fields.Boolean(default=True)

    _code_type_uniq = models.Constraint(
        'unique(code, port_type)',
        'Port code must be unique per port type.',
    )

    def _compute_display_name(self):
        for port in self:
            port.display_name = f'[{port.code}] {port.name}' if port.code else port.name


class LcType(models.Model):
    """Configurable Letter of Credit Types (Sight, Usance, Deferred, etc.)."""

    _name = 'lc.type'
    _description = 'LC Type'
    _order = 'sequence, name'

    sequence = fields.Integer(default=10)
    name = fields.Char(string='LC Type', required=True)
    code = fields.Char(string='Code', required=True)
    payment_timing = fields.Selection(
        [
            ('sight', 'At Sight'),
            ('usance', 'Usance / Deferred'),
            ('mixed', 'Mixed Payment'),
        ],
        string='Payment Timing',
        required=True,
        default='sight',
    )
    default_usance_days = fields.Integer(
        string='Default Usance Days',
        default=0,
        help='Default maturity period in days for Usance / Deferred LCs.',
    )
    requires_margin = fields.Boolean(string='Requires Bank Margin', default=True)
    description = fields.Text(string='Description')
    active = fields.Boolean(default=True)

    _code_uniq = models.Constraint(
        'unique(code)',
        'LC Type code must be unique.',
    )

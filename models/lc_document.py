from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class LcDocument(models.Model):
    """Trade document tracking and verification checklist for LC and Shipments."""

    _name = 'lc.document'
    _description = 'Trade Document Checklist'
    _inherit = [
        'mail.thread',
        'mail.activity.mixin',
        'lc.sequence.mixin',
        'lc.state.guard.mixin',
    ]
    _order = 'date desc, id desc'

    _sequence_code = 'lc.doc'

    document_type = fields.Selection(
        [
            ('pi', 'Proforma Invoice (PI)'),
            ('ci', 'Commercial Invoice (CI)'),
            ('pl', 'Packing List (PL)'),
            ('bl_awb', 'Bill of Lading / Air Waybill'),
            ('coo', 'Certificate of Origin (COO)'),
            ('insurance', 'Insurance Certificate / Cover Note'),
            ('be', 'Bill of Entry (B/E)'),
            ('other', 'Other Trade Document'),
        ],
        string='Document Type',
        required=True,
        tracking=True,
        default='ci',
    )
    document_number = fields.Char(string='Document Number / Ref', tracking=True)
    date = fields.Date(string='Document Date', default=fields.Date.context_today, tracking=True)
    received_date = fields.Date(string='Received Date', tracking=True)

    lc_id = fields.Many2one(
        'lc.application',
        string='Letter of Credit',
        index=True,
        tracking=True,
        ondelete='cascade',
    )
    shipment_id = fields.Many2one(
        'lc.shipment',
        string='Shipment',
        domain="[('lc_id', '=', lc_id)]",
        index=True,
        tracking=True,
        ondelete='cascade',
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        related='lc_id.company_id',
        store=True,
        readonly=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Issuer / Partner',
        tracking=True,
    )

    attachment_ids = fields.Many2many(
        'ir.attachment',
        'lc_document_attachment_rel',
        'doc_id',
        'attachment_id',
        string='Attached Files',
    )
    notes = fields.Text(string='Notes / Discrepancies')

    state = fields.Selection(
        [
            ('pending', 'Pending / Draft'),
            ('received', 'Received'),
            ('verified', 'Verified / Accepted'),
            ('rejected', 'Rejected / Discrepancy'),
        ],
        string='Status',
        default='pending',
        required=True,
        tracking=True,
    )

    def action_mark_received(self):
        self._ensure_state('pending', _('mark received'))
        for rec in self:
            rec.write({
                'state': 'received',
                'received_date': rec.received_date or fields.Date.context_today(rec),
            })

    def action_verify(self):
        self._ensure_state('received', _('verify'))
        self.write({'state': 'verified'})

    def action_reject(self):
        self._ensure_state(('pending', 'received'), _('reject'))
        self.write({'state': 'rejected'})

    def action_reset_pending(self):
        self._ensure_state(('rejected', 'received'), _('reset to pending'))
        self.write({'state': 'pending'})

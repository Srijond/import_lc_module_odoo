from datetime import timedelta

from odoo import api, fields, models


class LcDashboard(models.AbstractModel):
    """Backend data aggregator for the Import & LC Homepage Dashboard."""

    _name = 'lc.dashboard'
    _description = 'Import & LC Dashboard Data Provider'

    @api.model
    def get_dashboard_data(self):
        """Return a single structured payload for the Import & LC homepage dashboard."""
        today = fields.Date.context_today(self)
        company = self.env.company
        company_ids = self.env.companies.ids
        currency_symbol = company.currency_id.symbol or '৳'

        return {
            'company_name': company.name,
            'currency_symbol': currency_symbol,
            'today': fields.Date.to_string(today),
            'kpis': self._get_kpi_summary(company_ids, today),
            'pipeline': self._get_pipeline_stages(company_ids),
            'documents': self._get_document_readiness(company_ids),
            'cost_breakdown': self._get_cost_breakdown(company_ids),
            'active_lcs': self._get_active_lcs(company_ids, today),
            'live_shipments': self._get_live_shipments(company_ids),
        }

    def _get_kpi_summary(self, company_ids, today):
        Lc = self.env['lc.application']
        Pi = self.env['lc.proforma.invoice']
        Shipment = self.env['lc.shipment']
        Clearance = self.env['lc.customs.clearance']
        Doc = self.env['lc.document']

        active_lc_states = ('opened', 'partial_shipped', 'fully_shipped')
        active_lcs = Lc.search([
            ('company_id', 'in', company_ids),
            ('state', 'in', active_lc_states),
        ])
        draft_lcs = Lc.search_count([
            ('company_id', 'in', company_ids),
            ('state', 'in', ('draft', 'submitted')),
        ])

        expiry_horizon = today + timedelta(days=30)
        expiring_lcs = active_lcs.filtered(
            lambda l: l.expiry_date and l.expiry_date <= expiry_horizon
        )

        total_lc_bdt = sum(active_lcs.mapped('lc_amount_company'))
        margin_locked = sum(
            max((l.actual_margin_paid or 0.0) - (l.margin_refund_amount or 0.0), 0.0)
            for l in active_lcs
        )
        avg_utilization = (
            sum(active_lcs.mapped('utilization_rate')) / len(active_lcs)
            if active_lcs
            else 0.0
        )
        avg_progress = (
            sum(active_lcs.mapped('mandatory_progress_pct')) / len(active_lcs)
            if active_lcs
            else 0.0
        )

        pending_pis = Pi.search([
            ('company_id', 'in', company_ids),
            ('state', 'in', ('confirmed', 'po_created')),
        ])

        active_shipments = Shipment.search([
            ('company_id', 'in', company_ids),
            ('state', 'in', ('booked', 'in_transit', 'arrived', 'cleared')),
        ])
        in_transit_count = len(active_shipments.filtered(lambda s: s.state == 'in_transit'))
        arrived_count = len(active_shipments.filtered(lambda s: s.state == 'arrived'))
        total_shipments_bdt = sum(active_shipments.mapped('total_landed_cost_bdt'))

        pending_clearances = Clearance.search([
            ('company_id', 'in', company_ids),
            ('state', 'in', ('draft', 'be_submitted', 'assessed', 'duty_paid')),
        ])
        total_duty_bdt = sum(pending_clearances.mapped('total_duty_amount'))
        customs_sea_count = len(pending_clearances.filtered(lambda c: c.transport_mode == 'sea'))
        customs_air_count = len(pending_clearances.filtered(lambda c: c.transport_mode == 'air'))
        customs_road_count = len(pending_clearances.filtered(lambda c: c.transport_mode == 'land'))

        pending_docs = Doc.search_count([
            ('company_id', 'in', company_ids),
            ('state', 'in', ('pending', 'rejected')),
        ])
        ci_verified = Doc.search_count([
            ('company_id', 'in', company_ids),
            ('document_type', '=', 'ci'),
            ('state', '=', 'verified'),
        ])

        return {
            'active_lc_count': len(active_lcs),
            'draft_lc_count': draft_lcs,
            'expiring_lc_count': len(expiring_lcs),
            'total_lc_bdt': total_lc_bdt,
            'avg_utilization': round(avg_utilization, 1),
            'avg_progress': round(avg_progress, 1),
            'margin_locked': margin_locked,
            'pending_pi_count': len(pending_pis),
            'pending_pi_bdt': sum(pending_pis.mapped('amount_total_company')),
            'active_shipment_count': len(active_shipments),
            'in_transit_count': in_transit_count,
            'arrived_count': arrived_count,
            'active_shipments_bdt': total_shipments_bdt,
            'pending_clearance_count': len(pending_clearances),
            'pending_duty_bdt': total_duty_bdt,
            'customs_sea_count': customs_sea_count,
            'customs_air_count': customs_air_count,
            'customs_road_count': customs_road_count,
            'pending_doc_count': pending_docs,
            'ci_verified_count': ci_verified,
        }

    def _get_pipeline_stages(self, company_ids):
        Indent = self.env['lc.indent']
        Pi = self.env['lc.proforma.invoice']
        Lc = self.env['lc.application']
        Shipment = self.env['lc.shipment']
        Clearance = self.env['lc.customs.clearance']

        return [
            {
                'key': 'indent',
                'label': 'Indents',
                'sublabel': 'Open Offers',
                'count': Indent.search_count([
                    ('company_id', 'in', company_ids),
                    ('state', 'in', ('draft', 'confirmed')),
                ]),
                'model': 'lc.indent',
                'domain': [('state', 'in', ('draft', 'confirmed'))],
                'icon': 'fa-file-o',
                'tone': 'neutral',
            },
            {
                'key': 'pi',
                'label': 'Proforma Invoices',
                'sublabel': 'Confirmed / PO',
                'count': Pi.search_count([
                    ('company_id', 'in', company_ids),
                    ('state', 'in', ('confirmed', 'po_created')),
                ]),
                'model': 'lc.proforma.invoice',
                'domain': [('state', 'in', ('confirmed', 'po_created'))],
                'icon': 'fa-file-text-o',
                'tone': 'info',
            },
            {
                'key': 'lc',
                'label': 'Active LCs',
                'sublabel': 'Opened & Shipping',
                'count': Lc.search_count([
                    ('company_id', 'in', company_ids),
                    ('state', 'in', ('opened', 'partial_shipped', 'fully_shipped')),
                ]),
                'model': 'lc.application',
                'domain': [('state', 'in', ('opened', 'partial_shipped', 'fully_shipped'))],
                'icon': 'fa-university',
                'tone': 'primary',
            },
            {
                'key': 'transit',
                'label': 'In Transit',
                'sublabel': 'On Vessel / Air',
                'count': Shipment.search_count([
                    ('company_id', 'in', company_ids),
                    ('state', 'in', ('booked', 'in_transit')),
                ]),
                'model': 'lc.shipment',
                'domain': [('state', 'in', ('booked', 'in_transit'))],
                'icon': 'fa-ship',
                'tone': 'warning',
            },
            {
                'key': 'customs',
                'label': 'Customs & B/E',
                'sublabel': 'Port Clearance',
                'count': Clearance.search_count([
                    ('company_id', 'in', company_ids),
                    ('state', 'in', ('draft', 'be_submitted', 'assessed', 'duty_paid')),
                ]),
                'model': 'lc.customs.clearance',
                'domain': [('state', 'in', ('draft', 'be_submitted', 'assessed', 'duty_paid'))],
                'icon': 'fa-gavel',
                'tone': 'danger',
            },
            {
                'key': 'received',
                'label': 'Goods Received',
                'sublabel': 'In Warehouse',
                'count': Shipment.search_count([
                    ('company_id', 'in', company_ids),
                    ('state', '=', 'received'),
                ]),
                'model': 'lc.shipment',
                'domain': [('state', '=', 'received')],
                'icon': 'fa-check-circle',
                'tone': 'success',
            },
        ]

    def _get_document_readiness(self, company_ids):
        Doc = self.env['lc.document']
        docs = Doc.search([('company_id', 'in', company_ids)])

        def count_by(doc_type=None, state=None):
            res = docs
            if doc_type:
                res = res.filtered(lambda d: d.document_type == doc_type)
            if state:
                res = res.filtered(lambda d: d.state == state)
            return len(res)

        key_types = [
            ('ci', 'Commercial Invoice (CI)'),
            ('bl_awb', 'BL / AWB'),
            ('pl', 'Packing List (PL)'),
            ('be', 'Bill of Entry (B/E)'),
            ('coo', 'Certificate of Origin'),
            ('insurance', 'Insurance Cover'),
        ]
        by_type = []
        for code, label in key_types:
            total = count_by(doc_type=code)
            verified = count_by(doc_type=code, state='verified')
            pending = count_by(doc_type=code, state='pending') + count_by(doc_type=code, state='rejected')
            by_type.append({
                'code': code,
                'label': label,
                'total': total,
                'verified': verified,
                'pending': pending,
            })

        return {
            'total': len(docs),
            'pending': count_by(state='pending'),
            'received': count_by(state='received'),
            'verified': count_by(state='verified'),
            'rejected': count_by(state='rejected'),
            'by_type': by_type,
        }

    def _get_cost_breakdown(self, company_ids):
        shipments = self.env['lc.shipment'].search([
            ('company_id', 'in', company_ids),
            ('state', '!=', 'cancelled'),
        ])
        fob_val = sum(shipments.mapped('amount_total_company'))
        freight = sum(shipments.mapped('cost_freight'))
        insurance = sum(shipments.mapped('cost_insurance'))
        cnf = sum(shipments.mapped('cost_cnf'))
        duty = sum(shipments.mapped('cost_customs_duty'))
        other = sum(shipments.mapped('cost_other'))
        total = fob_val + freight + insurance + cnf + duty + other

        def pct(val):
            return round((val / total) * 100.0, 1) if total else 0.0

        return {
            'total': total,
            'items': [
                {'label': 'Product Cost (FOB/C&F)', 'amount': fob_val, 'percent': pct(fob_val), 'color': 'primary'},
                {'label': 'Customs Duty & Taxes', 'amount': duty, 'percent': pct(duty), 'color': 'danger'},
                {'label': 'Freight Charges', 'amount': freight, 'percent': pct(freight), 'color': 'info'},
                {'label': 'C&F & Handling', 'amount': cnf + other, 'percent': pct(cnf + other), 'color': 'warning'},
                {'label': 'Marine Insurance', 'amount': insurance, 'percent': pct(insurance), 'color': 'success'},
            ],
        }

    def _get_active_lcs(self, company_ids, today):
        lcs = self.env['lc.application'].search(
            [
                ('company_id', 'in', company_ids),
                ('state', 'not in', ('closed', 'cancelled')),
            ],
            order='expiry_date asc, id desc',
            limit=8,
        )
        state_labels = dict(lcs._fields['state'].selection)
        rows = []
        for lc in lcs:
            days_left = (lc.expiry_date - today).days if lc.expiry_date else None
            expiry_tone = 'normal'
            if days_left is not None:
                if days_left < 0:
                    expiry_tone = 'expired'
                elif days_left <= 15:
                    expiry_tone = 'urgent'
                elif days_left <= 30:
                    expiry_tone = 'warning'
            rows.append({
                'id': lc.id,
                'name': lc.name,
                'lc_number': lc.lc_number or 'Pending Bank No.',
                'partner_name': lc.partner_id.name,
                'bank_name': lc.issuing_bank_id.name or '—',
                'currency_symbol': lc.currency_id.symbol or '',
                'lc_amount': lc.lc_amount,
                'utilization_rate': round(lc.utilization_rate, 1),
                'expiry_date': fields.Date.to_string(lc.expiry_date) if lc.expiry_date else '—',
                'days_left': days_left,
                'expiry_tone': expiry_tone,
                'state': lc.state,
                'state_label': state_labels.get(lc.state, lc.state),
                'mandatory_steps_done': lc.mandatory_steps_done,
                'mandatory_steps_total': lc.mandatory_steps_total,
                'mandatory_progress_pct': lc.mandatory_progress_pct,
                'shipping_mode_badge': lc.shipping_mode_badge,
                'last_stage_label': lc.last_stage_label,
                'steps': [
                    {'code': 'PI/PO', 'done': lc.step_pi_po_done},
                    {'code': 'LC', 'done': lc.step_lc_opened_done},
                    {'code': 'Ship', 'done': lc.step_shipped_done},
                    {'code': 'Docs', 'done': lc.step_docs_verified_done},
                    {'code': 'B/E', 'done': lc.step_customs_released_done},
                    {'code': 'Recv', 'done': lc.step_goods_received_done},
                    {'code': 'Cost', 'done': lc.step_landed_cost_done},
                    {'code': 'Bill', 'done': lc.step_bills_settled_done},
                ],
            })
        return rows

    def _get_live_shipments(self, company_ids):
        shipments = self.env['lc.shipment'].search(
            [
                ('company_id', 'in', company_ids),
                ('state', '!=', 'cancelled'),
            ],
            order='eta asc, id desc',
            limit=8,
        )
        state_labels = dict(shipments._fields['state'].selection)
        rows = []
        for shp in shipments:
            clearance = shp.customs_clearance_ids.filtered(lambda c: c.state != 'cancelled')[:1]
            be_status = 'Not Started'
            if clearance:
                be_labels = dict(clearance._fields['state'].selection)
                be_status = f"{clearance.be_number} ({be_labels.get(clearance.state, clearance.state)})"
            rows.append({
                'id': shp.id,
                'name': shp.name,
                'lc_name': shp.lc_id.lc_number or shp.lc_id.name,
                'partner_name': shp.partner_id.name,
                'bl_awb_number': shp.bl_awb_number or '—',
                'eta': fields.Date.to_string(shp.eta) if shp.eta else '—',
                'be_status': be_status,
                'total_landed_cost_bdt': shp.total_landed_cost_bdt,
                'state': shp.state,
                'state_label': state_labels.get(shp.state, shp.state),
            })
        return rows

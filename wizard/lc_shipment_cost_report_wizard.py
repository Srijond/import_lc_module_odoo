from collections import defaultdict

from odoo import _, api, fields, models


class LcShipmentCostReportWizard(models.TransientModel):
    """LC-wise Shipment, Product Quantity, Unit Price, Duty (CD/RD) & Charges (C&F, Freight) Report."""

    _name = 'lc.shipment.cost.report.wizard'
    _description = 'LC-wise Shipment Costing Report'
    _inherit = ['lc.report.wizard.base']

    # ------------------------------------------------------------------
    # Report-Specific Search Filters
    # ------------------------------------------------------------------
    lc_ids = fields.Many2many(
        'lc.application',
        'lc_ship_cost_rpt_lc_rel',
        'wizard_id',
        'lc_id',
        string='Letter(s) of Credit',
        help='Leave empty to include all LCs matching the date range.',
    )
    shipment_ids = fields.Many2many(
        'lc.shipment',
        'lc_ship_cost_rpt_ship_rel',
        'wizard_id',
        'shipment_id',
        string='Shipments',
        domain="[('lc_id', 'in', lc_ids)]",
        help='Optional: filter specific shipments under the selected LC(s).',
    )
    product_ids = fields.Many2many(
        'product.product',
        'lc_ship_cost_rpt_prod_rel',
        'wizard_id',
        'product_id',
        string='Products',
        help='Optional: filter specific products.',
    )
    cost_allocation_mode = fields.Selection(
        [
            ('shipment', 'Shipment Level (Consolidated)'),
            ('by_value', 'Per-Product (Allocate by Value)'),
            ('by_qty', 'Per-Product (Allocate by Quantity)'),
        ],
        string='Cost Allocation',
        required=True,
        default='shipment',
        help=(
            'Shipment Level shows CD, RD, C&F, Freight & Landed Cost consolidated per shipment. '
            'Per-Product modes split shipment costs proportionally across each product line '
            'and calculate Per-Unit Landed Cost.'
        ),
    )
    include_cancelled = fields.Boolean(
        string='Include Cancelled Shipments',
        default=False,
    )

    @api.onchange('lc_ids')
    def _onchange_lc_ids(self):
        if self.lc_ids and self.shipment_ids:
            self.shipment_ids = self.shipment_ids.filtered(lambda s: s.lc_id in self.lc_ids)

    # ------------------------------------------------------------------
    # Hook Overrides (Required by lc.report.wizard.base)
    # ------------------------------------------------------------------
    def _default_report_title(self):
        return _('LC-wise Shipment, Product & Costing Report')

    def _get_report_xmlid(self):
        return 'lc_flow.action_report_lc_shipment_cost'

    def _get_preview_template_xmlid(self):
        return 'lc_flow.report_lc_shipment_cost_body'

    @staticmethod
    def _allocate_amount(total_amount, weights):
        """Split total_amount proportionally by weights with exact rounding remainder on last item."""
        count = len(weights)
        if count == 0:
            return []
        total_weight = sum(weights)
        if not total_amount or not total_weight:
            return [0.0] * count
        allocated = []
        running = 0.0
        for idx, weight in enumerate(weights):
            if idx == count - 1:
                share = round(total_amount - running, 2)
            else:
                share = round(total_amount * (weight / total_weight), 2)
                running += share
            allocated.append(share)
        return allocated

    def _get_report_data(self):
        """Single Source of Truth used by HTML Preview, PDF, and XLSX."""
        self.ensure_one()
        domain = [('company_id', '=', self.company_id.id)]
        if self.lc_ids:
            domain.append(('lc_id', 'in', self.lc_ids.ids))
        if self.shipment_ids:
            domain.append(('id', 'in', self.shipment_ids.ids))
        if self.date_from:
            domain.append(('shipment_date', '>=', self.date_from))
        if self.date_to:
            domain.append(('shipment_date', '<=', self.date_to))
        if not self.include_cancelled:
            domain.append(('state', '!=', 'cancelled'))

        shipments = self.env['lc.shipment'].search(domain, order='lc_id, shipment_date asc, id asc')
        company_currency = self.company_id.currency_id
        alloc_mode = self.cost_allocation_mode or 'shipment'
        alloc_label = dict(self._fields['cost_allocation_mode'].selection).get(alloc_mode, '')

        # Group shipments by LC
        lc_map = defaultdict(list)
        for shipment in shipments:
            lc_map[shipment.lc_id].append(shipment)

        lc_groups = []
        grand_totals = {
            'lc_count': 0,
            'shipment_count': 0,
            'shipped_qty': 0.0,
            'received_qty': 0.0,
            'product_value_bdt': 0.0,
            'cd': 0.0,
            'rd': 0.0,
            'other_duty': 0.0,
            'cnf': 0.0,
            'freight': 0.0,
            'total_landed_cost': 0.0,
        }

        for lc, lc_shipments in lc_map.items():
            lc_totals = {
                'shipped_qty': 0.0,
                'received_qty': 0.0,
                'product_value_bdt': 0.0,
                'cd': 0.0,
                'rd': 0.0,
                'other_duty': 0.0,
                'cnf': 0.0,
                'freight': 0.0,
                'total_landed_cost': 0.0,
            }
            shipment_rows = []

            for shipment in lc_shipments:
                all_lines = shipment.line_ids
                lines = all_lines
                if self.product_ids:
                    lines = all_lines.filtered(lambda l: l.product_id in self.product_ids)
                    if not lines:
                        continue

                # Customs Duty breakdown (CD, RD, Other) from non-cancelled clearances
                cd_amount = 0.0
                rd_amount = 0.0
                other_duty_amount = 0.0
                active_clearances = shipment.customs_clearance_ids.filtered(lambda c: c.state != 'cancelled')
                for duty_line in active_clearances.mapped('duty_line_ids'):
                    if duty_line.duty_type == 'cd':
                        cd_amount += duty_line.amount
                    elif duty_line.duty_type == 'rd':
                        rd_amount += duty_line.amount
                    else:
                        other_duty_amount += duty_line.amount

                cnf_amount = shipment.cost_cnf or 0.0
                freight_amount = shipment.cost_freight or 0.0
                landed_cost_bdt = shipment.total_landed_cost_bdt or 0.0
                shipment_value_bdt = shipment.amount_total_company or 0.0

                # Compute per-line cost allocations across ALL shipment lines first
                # so filtering a single product keeps its true proportional share.
                alloc_by_line_id = {}
                if all_lines:
                    if alloc_mode == 'by_qty':
                        weights = [l.product_qty or 0.0 for l in all_lines]
                    else:
                        # by_value (also fallback if weights needed)
                        weights = [l.price_subtotal or 0.0 for l in all_lines]
                        if not any(weights):
                            weights = [l.product_qty or 0.0 for l in all_lines]

                    cd_shares = self._allocate_amount(cd_amount, weights)
                    rd_shares = self._allocate_amount(rd_amount, weights)
                    other_duty_shares = self._allocate_amount(other_duty_amount, weights)
                    cnf_shares = self._allocate_amount(cnf_amount, weights)
                    freight_shares = self._allocate_amount(freight_amount, weights)
                    landed_shares = self._allocate_amount(landed_cost_bdt, weights)
                    val_bdt_shares = self._allocate_amount(shipment_value_bdt, weights)

                    for idx, l in enumerate(all_lines):
                        alloc_by_line_id[l.id] = {
                            'cd': cd_shares[idx],
                            'rd': rd_shares[idx],
                            'other_duty': other_duty_shares[idx],
                            'cnf': cnf_shares[idx],
                            'freight': freight_shares[idx],
                            'landed_cost': landed_shares[idx],
                            'value_bdt': val_bdt_shares[idx],
                        }

                product_lines = []
                ship_qty = 0.0
                ship_rec_qty = 0.0
                ship_alloc_cd = 0.0
                ship_alloc_rd = 0.0
                ship_alloc_other_duty = 0.0
                ship_alloc_cnf = 0.0
                ship_alloc_freight = 0.0
                ship_alloc_landed = 0.0
                ship_alloc_val_bdt = 0.0

                for line in lines:
                    ship_qty += line.product_qty
                    ship_rec_qty += line.received_qty
                    alloc = alloc_by_line_id.get(line.id, {
                        'cd': 0.0, 'rd': 0.0, 'other_duty': 0.0,
                        'cnf': 0.0, 'freight': 0.0, 'landed_cost': 0.0, 'value_bdt': 0.0,
                    })
                    unit_landed = (alloc['landed_cost'] / line.product_qty) if line.product_qty else 0.0
                    ship_alloc_cd += alloc['cd']
                    ship_alloc_rd += alloc['rd']
                    ship_alloc_other_duty += alloc['other_duty']
                    ship_alloc_cnf += alloc['cnf']
                    ship_alloc_freight += alloc['freight']
                    ship_alloc_landed += alloc['landed_cost']
                    ship_alloc_val_bdt += alloc['value_bdt']

                    product_lines.append({
                        'product_name': line.product_id.display_name or line.name or '-',
                        'uom': line.uom_id.name if line.uom_id else '',
                        'shipped_qty': line.product_qty,
                        'received_qty': line.received_qty,
                        'unit_price': line.price_unit,
                        'subtotal': line.price_subtotal,
                        'currency_symbol': shipment.currency_id.symbol or shipment.currency_id.name or '',
                        'cd': alloc['cd'],
                        'rd': alloc['rd'],
                        'cnf': alloc['cnf'],
                        'freight': alloc['freight'],
                        'landed_cost': alloc['landed_cost'],
                        'unit_landed_cost': unit_landed,
                    })

                if not product_lines:
                    product_lines.append({
                        'product_name': _('(No product lines)'),
                        'uom': '',
                        'shipped_qty': 0.0,
                        'received_qty': 0.0,
                        'unit_price': 0.0,
                        'subtotal': 0.0,
                        'currency_symbol': shipment.currency_id.symbol or '',
                        'cd': cd_amount,
                        'rd': rd_amount,
                        'cnf': cnf_amount,
                        'freight': freight_amount,
                        'landed_cost': landed_cost_bdt,
                        'unit_landed_cost': 0.0,
                    })

                # In per-product mode with product filter active, totals reflect the visible allocated shares
                use_alloc_totals = alloc_mode != 'shipment' and bool(self.product_ids)
                eff_val_bdt = ship_alloc_val_bdt if use_alloc_totals else shipment_value_bdt
                eff_cd = ship_alloc_cd if use_alloc_totals else cd_amount
                eff_rd = ship_alloc_rd if use_alloc_totals else rd_amount
                eff_other_duty = ship_alloc_other_duty if use_alloc_totals else other_duty_amount
                eff_cnf = ship_alloc_cnf if use_alloc_totals else cnf_amount
                eff_freight = ship_alloc_freight if use_alloc_totals else freight_amount
                eff_landed = ship_alloc_landed if use_alloc_totals else landed_cost_bdt

                shipment_rows.append({
                    'shipment_name': shipment.name,
                    'bl_awb': shipment.bl_awb_number or '-',
                    'shipment_date': fields.Date.to_string(shipment.shipment_date) if shipment.shipment_date else '-',
                    'transport_mode': dict(shipment._fields['transport_mode'].selection).get(shipment.transport_mode, ''),
                    'state': dict(shipment._fields['state'].selection).get(shipment.state, shipment.state),
                    'lines': product_lines,
                    'rowspan': len(product_lines),
                    'shipped_qty': ship_qty,
                    'received_qty': ship_rec_qty,
                    'product_value_bdt': eff_val_bdt,
                    'cd': eff_cd,
                    'rd': eff_rd,
                    'other_duty': eff_other_duty,
                    'cnf': eff_cnf,
                    'freight': eff_freight,
                    'total_landed_cost': eff_landed,
                })

                lc_totals['shipped_qty'] += ship_qty
                lc_totals['received_qty'] += ship_rec_qty
                lc_totals['product_value_bdt'] += eff_val_bdt
                lc_totals['cd'] += eff_cd
                lc_totals['rd'] += eff_rd
                lc_totals['other_duty'] += eff_other_duty
                lc_totals['cnf'] += eff_cnf
                lc_totals['freight'] += eff_freight
                lc_totals['total_landed_cost'] += eff_landed

            if not shipment_rows:
                continue

            lc_groups.append({
                'lc_ref': lc.name,
                'lc_number': lc.lc_number or lc.name,
                'supplier': lc.partner_id.name or '-',
                'bank': lc.issuing_bank_id.name or '-',
                'currency': lc.currency_id.name or '',
                'lc_amount': lc.lc_amount,
                'shipments': shipment_rows,
                'totals': lc_totals,
            })

            grand_totals['lc_count'] += 1
            grand_totals['shipment_count'] += len(shipment_rows)
            for key in (
                'shipped_qty', 'received_qty', 'product_value_bdt',
                'cd', 'rd', 'other_duty', 'cnf', 'freight', 'total_landed_cost',
            ):
                grand_totals[key] += lc_totals[key]

        return {
            'title': self.report_title or self._default_report_title(),
            'company_name': self.company_id.name,
            'company_currency': company_currency.symbol or company_currency.name or 'BDT',
            'printed_on': fields.Datetime.context_timestamp(self, fields.Datetime.now()).strftime('%Y-%m-%d %H:%M'),
            'allocation_mode': alloc_mode,
            'allocation_label': alloc_label,
            'is_allocated': alloc_mode != 'shipment',
            'filters': {
                'lcs': ', '.join(self.lc_ids.mapped(lambda l: l.lc_number or l.name)) if self.lc_ids else _('All LCs'),
                'date_from': fields.Date.to_string(self.date_from) if self.date_from else '-',
                'date_to': fields.Date.to_string(self.date_to) if self.date_to else '-',
                'products': ', '.join(self.product_ids.mapped('display_name')) if self.product_ids else _('All Products'),
            },
            'lc_groups': lc_groups,
            'grand_totals': grand_totals,
        }

    def _write_xlsx(self, workbook, data):
        """Generate formatted Excel workbook from the shared report data."""
        sheet = workbook.add_worksheet('LC Shipment Costing')
        sheet.set_landscape()
        sheet.fit_to_pages(1, 0)

        is_allocated = data.get('is_allocated', False)
        last_col = 13 if is_allocated else 12

        # Formats
        title_fmt = workbook.add_format({
            'bold': True, 'font_size': 14, 'font_color': '#FFFFFF',
            'bg_color': '#0B1221', 'align': 'left', 'valign': 'vcenter',
        })
        meta_label_fmt = workbook.add_format({'bold': True, 'font_size': 10, 'font_color': '#334155'})
        meta_val_fmt = workbook.add_format({'font_size': 10, 'font_color': '#0F172A'})
        header_fmt = workbook.add_format({
            'bold': True, 'font_size': 10, 'font_color': '#FFFFFF',
            'bg_color': '#1E293B', 'border': 1, 'align': 'center', 'valign': 'vcenter', 'text_wrap': True,
        })
        lc_banner_fmt = workbook.add_format({
            'bold': True, 'font_size': 10, 'font_color': '#0369A1',
            'bg_color': '#E0F2FE', 'border': 1, 'align': 'left', 'valign': 'vcenter',
        })
        text_fmt = workbook.add_format({'border': 1, 'font_size': 10, 'valign': 'vcenter'})
        num_fmt = workbook.add_format({'border': 1, 'font_size': 10, 'num_format': '#,##0.00', 'valign': 'vcenter'})
        unit_cost_fmt = workbook.add_format({
            'border': 1, 'bold': True, 'font_size': 10, 'num_format': '#,##0.00',
            'bg_color': '#F0F9FF', 'font_color': '#0C4A6E', 'valign': 'vcenter',
        })
        subtotal_label_fmt = workbook.add_format({
            'bold': True, 'border': 1, 'bg_color': '#F1F5F9', 'font_size': 10, 'align': 'right',
        })
        subtotal_num_fmt = workbook.add_format({
            'bold': True, 'border': 1, 'bg_color': '#F1F5F9', 'font_size': 10, 'num_format': '#,##0.00',
        })
        grand_label_fmt = workbook.add_format({
            'bold': True, 'border': 1, 'bg_color': '#0B1221', 'font_color': '#FFFFFF',
            'font_size': 10, 'align': 'right',
        })
        grand_num_fmt = workbook.add_format({
            'bold': True, 'border': 1, 'bg_color': '#0B1221', 'font_color': '#FFFFFF',
            'font_size': 10, 'num_format': '#,##0.00',
        })

        # Title Banner
        sheet.set_row(0, 28)
        sheet.merge_range(0, 0, 0, last_col, f"  {data['title']} — {data['company_name']}", title_fmt)

        # Filter Summary
        sheet.write(1, 0, 'LC Filter:', meta_label_fmt)
        sheet.merge_range(1, 1, 1, 4, data['filters']['lcs'], meta_val_fmt)
        sheet.write(1, 5, 'Allocation:', meta_label_fmt)
        sheet.merge_range(1, 6, 1, 8, data.get('allocation_label', ''), meta_val_fmt)
        sheet.write(1, 9, 'Date Range:', meta_label_fmt)
        sheet.merge_range(1, 10, 1, last_col, f"{data['filters']['date_from']} to {data['filters']['date_to']}", meta_val_fmt)

        # Table Headers
        curr = data['company_currency']
        headers = [
            'LC Number', 'Shipment / BL', 'Date', 'Product',
            'Shipped Qty', 'Received Qty', 'Unit Price', 'Product Value',
            f'CD ({curr})', f'RD ({curr})', f'C&F Charge ({curr})',
            f'Freight Charge ({curr})', f'Total Landed Cost ({curr})',
        ]
        if is_allocated:
            headers.append(f'Unit Landed Cost ({curr})')

        row = 3
        sheet.set_row(row, 26)
        for col, h in enumerate(headers):
            sheet.write(row, col, h, header_fmt)
        row += 1

        # Data Rows
        for lc_group in data['lc_groups']:
            sheet.set_row(row, 22)
            sheet.merge_range(
                row, 0, row, last_col,
                f"LC: {lc_group['lc_number']} ({lc_group['lc_ref']})  |  Supplier: {lc_group['supplier']}  |  Bank: {lc_group['bank']}",
                lc_banner_fmt,
            )
            row += 1

            for ship in lc_group['shipments']:
                for idx, line in enumerate(ship['lines']):
                    is_first = idx == 0
                    sheet.write(row, 0, lc_group['lc_number'] if is_first else '', text_fmt)
                    sheet.write(row, 1, f"{ship['shipment_name']} ({ship['bl_awb']})" if is_first else '', text_fmt)
                    sheet.write(row, 2, ship['shipment_date'] if is_first else '', text_fmt)
                    sheet.write(row, 3, line['product_name'], text_fmt)
                    sheet.write_number(row, 4, line['shipped_qty'], num_fmt)
                    sheet.write_number(row, 5, line['received_qty'], num_fmt)
                    sheet.write_number(row, 6, line['unit_price'], num_fmt)
                    sheet.write_number(row, 7, line['subtotal'], num_fmt)

                    if is_allocated:
                        sheet.write_number(row, 8, line['cd'], num_fmt)
                        sheet.write_number(row, 9, line['rd'], num_fmt)
                        sheet.write_number(row, 10, line['cnf'], num_fmt)
                        sheet.write_number(row, 11, line['freight'], num_fmt)
                        sheet.write_number(row, 12, line['landed_cost'], num_fmt)
                        sheet.write_number(row, 13, line['unit_landed_cost'], unit_cost_fmt)
                    elif is_first:
                        sheet.write_number(row, 8, ship['cd'], num_fmt)
                        sheet.write_number(row, 9, ship['rd'], num_fmt)
                        sheet.write_number(row, 10, ship['cnf'], num_fmt)
                        sheet.write_number(row, 11, ship['freight'], num_fmt)
                        sheet.write_number(row, 12, ship['total_landed_cost'], num_fmt)
                    else:
                        for c in range(8, 13):
                            sheet.write(row, c, '', text_fmt)
                    row += 1

            # LC Subtotal Row
            t = lc_group['totals']
            sheet.merge_range(row, 0, row, 3, f"Subtotal — {lc_group['lc_number']}", subtotal_label_fmt)
            sheet.write_number(row, 4, t['shipped_qty'], subtotal_num_fmt)
            sheet.write_number(row, 5, t['received_qty'], subtotal_num_fmt)
            sheet.write(row, 6, '', subtotal_label_fmt)
            sheet.write_number(row, 7, t['product_value_bdt'], subtotal_num_fmt)
            sheet.write_number(row, 8, t['cd'], subtotal_num_fmt)
            sheet.write_number(row, 9, t['rd'], subtotal_num_fmt)
            sheet.write_number(row, 10, t['cnf'], subtotal_num_fmt)
            sheet.write_number(row, 11, t['freight'], subtotal_num_fmt)
            sheet.write_number(row, 12, t['total_landed_cost'], subtotal_num_fmt)
            if is_allocated:
                avg_unit = (t['total_landed_cost'] / t['shipped_qty']) if t['shipped_qty'] else 0.0
                sheet.write_number(row, 13, avg_unit, subtotal_num_fmt)
            row += 1

        # Grand Total Row
        gt = data['grand_totals']
        sheet.set_row(row, 24)
        sheet.merge_range(row, 0, row, 3, 'GRAND TOTAL', grand_label_fmt)
        sheet.write_number(row, 4, gt['shipped_qty'], grand_num_fmt)
        sheet.write_number(row, 5, gt['received_qty'], grand_num_fmt)
        sheet.write(row, 6, '', grand_label_fmt)
        sheet.write_number(row, 7, gt['product_value_bdt'], grand_num_fmt)
        sheet.write_number(row, 8, gt['cd'], grand_num_fmt)
        sheet.write_number(row, 9, gt['rd'], grand_num_fmt)
        sheet.write_number(row, 10, gt['cnf'], grand_num_fmt)
        sheet.write_number(row, 11, gt['freight'], grand_num_fmt)
        sheet.write_number(row, 12, gt['total_landed_cost'], grand_num_fmt)
        if is_allocated:
            grand_unit = (gt['total_landed_cost'] / gt['shipped_qty']) if gt['shipped_qty'] else 0.0
            sheet.write_number(row, 13, grand_unit, grand_num_fmt)

        # Column widths
        widths = [18, 24, 12, 32, 13, 13, 13, 16, 15, 15, 17, 17, 20]
        if is_allocated:
            widths.append(20)
        for col, w in enumerate(widths):
            sheet.set_column(col, col, w)

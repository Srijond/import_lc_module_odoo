from odoo import api, models


class LcInventoryExplorer(models.AbstractModel):
    """Backend data provider for the Split-Screen Inventory Explorer."""

    _name = 'lc.inventory.explorer'
    _description = 'Inventory Explorer Data Provider'

    @api.model
    def get_explorer_init_data(self, filters=None):
        """Return warehouses, categories, and filtered inventory locations with stock balance."""
        company_ids = self.env.companies.ids
        warehouses = self.env['stock.warehouse'].search_read(
            [('company_id', 'in', company_ids)],
            ['id', 'name'],
            order='name asc',
        )
        categories = self.env['product.category'].search_read(
            [],
            ['id', 'complete_name'],
            order='name asc',
        )
        categories.sort(key=lambda c: c['complete_name'] or '')
        locations = self.get_inventory_locations(filters=filters)
        return {
            'currency_symbol': self.env.company.currency_id.symbol or '৳',
            'warehouses': warehouses,
            'categories': categories,
            'locations': locations,
        }

    @api.model
    def get_inventory_locations(self, filters=None):
        """Fetch internal & transit stock locations along with their total stock balance."""
        filters = filters or {}
        company_ids = self.env.companies.ids
        domain = [
            ('active', '=', True),
            ('usage', 'in', ('internal', 'transit')),
            '|',
            ('company_id', '=', False),
            ('company_id', 'in', company_ids),
        ]
        if filters.get('name'):
            domain.append(('complete_name', 'ilike', filters['name'].strip()))
        if filters.get('usage') and filters['usage'] != 'all':
            domain.append(('usage', '=', filters['usage']))
        if filters.get('warehouse_id'):
            domain.append(('warehouse_id', '=', int(filters['warehouse_id'])))

        locations = self.env['stock.location'].search(domain, order='complete_name asc')

        # Aggregate quant quantities per location in a single query
        qty_by_loc = {}
        if locations:
            quant_groups = self.env['stock.quant']._read_group(
                domain=[('location_id', 'in', locations.ids)],
                groupby=['location_id'],
                aggregates=['quantity:sum'],
            )
            for loc, qty_sum in quant_groups:
                qty_by_loc[loc.id] = qty_sum or 0.0

        usage_labels = dict(locations._fields['usage'].selection)
        return [
            {
                'id': loc.id,
                'name': loc.name,
                'complete_name': loc.complete_name,
                'usage': loc.usage,
                'usage_label': usage_labels.get(loc.usage, loc.usage),
                'warehouse_name': loc.warehouse_id.name or '—',
                'stock_balance': round(qty_by_loc.get(loc.id, 0.0), 2),
            }
            for loc in locations
        ]

    @api.model
    def get_location_stock(self, location_id, filters=None):
        """Fetch product-wise stock, unit cost, total cost, and vendor for a given location."""
        if not location_id:
            return {'rows': [], 'total_qty': 0.0, 'total_cost': 0.0}

        filters = filters or {}
        domain = [('location_id', '=', int(location_id))]

        if filters.get('category_id'):
            domain.append(('product_id.categ_id', 'child_of', int(filters['category_id'])))
        if filters.get('search'):
            term = filters['search'].strip()
            domain += [
                '|',
                '|',
                ('product_id.name', 'ilike', term),
                ('product_id.default_code', 'ilike', term),
                ('product_id.barcode', 'ilike', term),
            ]

        quants = self.env['stock.quant'].search(domain, order='product_id asc, id asc')

        # Group by product in case multiple lots/packages exist in the same location
        by_product = {}
        for q in quants:
            prod = q.product_id
            if prod.id not in by_product:
                unit_cost = prod.standard_price or 0.0
                vendor = prod.seller_ids[:1].partner_id.name if prod.seller_ids else '—'
                by_product[prod.id] = {
                    'product_id': prod.id,
                    'sku': prod.default_code or '—',
                    'product_name': prod.display_name,
                    'barcode': prod.barcode or '—',
                    'category_name': prod.categ_id.name or '—',
                    'uom_name': prod.uom_id.name or '',
                    'quantity': 0.0,
                    'reserved_quantity': 0.0,
                    'available_quantity': 0.0,
                    'unit_cost': unit_cost,
                    'total_cost': 0.0,
                    'vendor_name': vendor,
                }
            entry = by_product[prod.id]
            entry['quantity'] += q.quantity
            entry['reserved_quantity'] += q.reserved_quantity
            entry['available_quantity'] += q.available_quantity
            entry['total_cost'] = entry['quantity'] * entry['unit_cost']

        rows = list(by_product.values())
        total_qty = sum(r['quantity'] for r in rows)
        total_cost = sum(r['total_cost'] for r in rows)
        return {
            'rows': rows,
            'total_qty': round(total_qty, 2),
            'total_cost': round(total_cost, 2),
        }

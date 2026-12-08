{
    'name': 'Import & LC Management (LCFlow)',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Purchase',
    'summary': 'End-to-end Import, Proforma Invoice, Letter of Credit & Shipment Management for Bangladesh importers',
    'description': """
Import & LC Management (LCFlow)
===============================
Manage the complete commercial import lifecycle in Odoo:
- Import Indents (local indentor offers)
- Proforma Invoices (PI) linked to Purchase Orders
- Letter of Credit (LC Master), Margin, Bank Charges & Amendments
- Multi-Shipment Partial Shipment Tracking (Sea / Air / Land)
    """,
    'author': 'Local Customization',
    'depends': [
        'purchase_stock',
        'stock',
        'stock_landed_costs',
        'account',
        'mail',
    ],
    'data': [
        'security/lc_security.xml',
        'security/ir.access.csv',
        'data/lc_sequence_data.xml',
        'data/lc_master_data.xml',
        'views/lc_master_data_views.xml',
        'views/lc_indent_views.xml',
        'views/lc_proforma_invoice_views.xml',
        'views/lc_application_views.xml',
        'views/lc_settlement_wizard_views.xml',
        'views/lc_amendment_views.xml',
        'views/lc_shipment_views.xml',
        'views/lc_document_views.xml',
        'views/lc_customs_clearance_views.xml',
        'views/stock_picking_views.xml',
        'views/account_move_views.xml',
        'views/stock_landed_cost_views.xml',
        'views/purchase_order_views.xml',
        'views/res_partner_views.xml',
        'views/res_config_settings_views.xml',
        'views/lc_dashboard_views.xml',
        'views/lc_inventory_explorer_views.xml',
        'views/lc_analytics_views.xml',
        'report/lc_reports.xml',
        'report/lc_report_templates.xml',
        'wizard/lc_report_wizard_base_views.xml',
        'wizard/lc_shipment_cost_report_views.xml',
        'report/lc_shipment_cost_report_templates.xml',
        'views/lc_menus.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            ('prepend', 'lc_flow/static/src/theme/primary_variables.scss'),
        ],
        'web.assets_backend': [
            'lc_flow/static/src/theme/backend_theme.scss',
            'lc_flow/static/src/services/lc_ui_service.js',
            'lc_flow/static/src/webclient/left_drawer.js',
            'lc_flow/static/src/webclient/left_drawer.xml',
            'lc_flow/static/src/webclient/left_drawer.scss',
            'lc_flow/static/src/chatter/chatter_drawer.js',
            'lc_flow/static/src/chatter/chatter_drawer.scss',
            'lc_flow/static/src/dashboard/lc_dashboard.js',
            'lc_flow/static/src/dashboard/lc_dashboard.xml',
            'lc_flow/static/src/dashboard/lc_dashboard.scss',
            'lc_flow/static/src/inventory_explorer/inventory_explorer.js',
            'lc_flow/static/src/inventory_explorer/inventory_explorer.xml',
            'lc_flow/static/src/inventory_explorer/inventory_explorer.scss',
            'lc_flow/static/src/report/report_wizard.scss',
        ],
    },
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}

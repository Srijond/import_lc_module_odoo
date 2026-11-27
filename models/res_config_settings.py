from odoo import fields, models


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

    def execute(self):
        res = super().execute()
        if self.env.context.get('module') == 'lc_flow':
            return {'type': 'ir.actions.client', 'tag': 'reload'}
        return res

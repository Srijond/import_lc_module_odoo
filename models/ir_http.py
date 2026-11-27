from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        info = super().session_info()
        params = self.env['ir.config_parameter'].sudo()
        info['lc_flow_ui'] = {
            'menu_layout': params.get_str('lc_flow.menu_layout', 'left_drawer'),
            'chatter_default_hidden': params.get_bool('lc_flow.chatter_default_hidden', True),
        }
        return info

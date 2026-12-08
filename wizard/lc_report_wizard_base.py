from odoo import _, api, fields, models
from odoo.exceptions import UserError


class LcReportWizardBase(models.AbstractModel):
    """Reusable base search criteria & report launcher for all LC Flow reports.

    Child reports inherit this AbstractModel, add their own filter fields,
    and override the 3 hook methods:
      - _get_report_xmlid()
      - _get_report_data()
      - _write_xlsx(workbook, data)

    Optionally override:
      - _default_report_title()
      - _get_preview_template_xmlid()
      - _get_xlsx_filename()
      - _validate_filters()
    """

    _name = 'lc.report.wizard.base'
    _description = 'Base Reusable Report Search Criteria'

    # ------------------------------------------------------------------
    # Report Configuration (Left Panel)
    # ------------------------------------------------------------------
    report_title = fields.Char(
        string='Report Title',
        default=lambda self: self._default_report_title(),
    )
    show_header_footer = fields.Boolean(
        string='Header & Footer',
        default=True,
        help='Include company header and footer in PDF print output.',
    )

    # ------------------------------------------------------------------
    # Page Setup (Left Panel)
    # ------------------------------------------------------------------
    orientation = fields.Selection(
        [
            ('Portrait', 'Portrait'),
            ('Landscape', 'Landscape'),
        ],
        string='Orientation',
        required=True,
        default='Landscape',
    )
    paper_size = fields.Selection(
        [
            ('A4', 'A4'),
            ('Letter', 'Letter'),
            ('Legal', 'Legal'),
        ],
        string='Page Size',
        required=True,
        default='A4',
    )
    margin_top = fields.Float(string='Top (mm)', default=15.0)
    margin_bottom = fields.Float(string='Bottom (mm)', default=15.0)
    margin_left = fields.Float(string='Left (mm)', default=10.0)
    margin_right = fields.Float(string='Right (mm)', default=10.0)

    # ------------------------------------------------------------------
    # Common Filters (Available to all child reports)
    # ------------------------------------------------------------------
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
    )
    date_from = fields.Date(string='Date From')
    date_to = fields.Date(string='Date To')

    # ------------------------------------------------------------------
    # Hook Methods (Override in child report wizards)
    # ------------------------------------------------------------------
    def _default_report_title(self):
        return self._description or _('LC Report')

    def _get_report_xmlid(self):
        raise NotImplementedError(_('Child report wizard must implement _get_report_xmlid().'))

    def _get_preview_template_xmlid(self):
        """QWeb template rendered inline on the same page when clicking Preview."""
        raise NotImplementedError(_('Child report wizard must implement _get_preview_template_xmlid().'))

    def _get_report_data(self):
        """Single Source of Truth: returns structured dict for Preview, PDF, and XLSX."""
        raise NotImplementedError(_('Child report wizard must implement _get_report_data().'))

    def _write_xlsx(self, workbook, data):
        """Write formatted Excel sheets using xlsxwriter."""
        raise NotImplementedError(_('Child report wizard must implement _write_xlsx(workbook, data).'))

    def _get_xlsx_filename(self):
        title = (self.report_title or self._default_report_title() or 'lc_report').strip()
        safe = ''.join(ch if ch.isalnum() or ch in ('-', '_') else '_' for ch in title)
        return f'{safe}.xlsx'

    def _validate_filters(self):
        self.ensure_one()
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise UserError(_('Date From cannot be later than Date To.'))

    # ------------------------------------------------------------------
    # Dynamic Paper Format Helper
    # ------------------------------------------------------------------
    def _apply_paperformat(self, report_action):
        """Apply user-selected Page Setup (orientation, paper size, margins) to the PDF report."""
        self.ensure_one()
        paperformat = self.env.ref('lc_flow.paperformat_lc_dynamic_report', raise_if_not_found=False)
        if not paperformat:
            return
        paperformat.sudo().write({
            'format': self.paper_size or 'A4',
            'orientation': self.orientation or 'Landscape',
            'margin_top': max(self.margin_top or 0.0, 0.0),
            'margin_bottom': max(self.margin_bottom or 0.0, 0.0),
            'margin_left': max(self.margin_left or 0.0, 0.0),
            'margin_right': max(self.margin_right or 0.0, 0.0),
        })
        if report_action.paperformat_id != paperformat:
            report_action.sudo().write({'paperformat_id': paperformat.id})

    # ------------------------------------------------------------------
    # Common UI Actions (Preview in New Tab / PDF / XLSX)
    # ------------------------------------------------------------------
    def action_preview(self):
        """Open QWeb HTML preview in a separate page (new browser tab)."""
        self.ensure_one()
        self._validate_filters()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/lc_flow/report/preview/{self._name}/{self.id}',
            'target': 'new',
        }

    def action_print_pdf(self):
        """Generate and download QWeb PDF using selected page setup."""
        self.ensure_one()
        self._validate_filters()
        report_action = self.env.ref(self._get_report_xmlid())
        self._apply_paperformat(report_action)
        return report_action.report_action(self)

    def action_export_xlsx(self):
        """Trigger direct .xlsx download via the generic report export controller."""
        self.ensure_one()
        self._validate_filters()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/lc_flow/report/xlsx/{self._name}/{self.id}',
            'target': 'self',
        }

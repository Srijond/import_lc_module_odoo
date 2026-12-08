import html
import io
from urllib.parse import quote

import xlsxwriter

from odoo import http
from odoo.http import request


class LcReportExportController(http.Controller):
    """Generic Preview, PDF & XLSX endpoints for all wizards inheriting lc.report.wizard.base."""

    def _get_authorized_wizard(self, model_name, wizard_id):
        if model_name not in request.env:
            return None
        model = request.env[model_name]
        base_cls = type(request.env['lc.report.wizard.base'])
        if not isinstance(model, base_cls):
            return None
        wizard = model.browse(wizard_id).exists()
        if not wizard:
            return None
        wizard.check_access('read')
        return wizard

    @http.route(
        '/lc_flow/report/preview/<string:model_name>/<int:wizard_id>',
        type='http',
        auth='user',
        methods=['GET'],
    )
    def preview_report_html(self, model_name, wizard_id, **kwargs):
        wizard = self._get_authorized_wizard(model_name, wizard_id)
        if not wizard:
            return request.not_found()

        data = wizard._get_report_data()
        body_html = request.env['ir.qweb']._render(
            wizard._get_preview_template_xmlid(),
            {
                'doc': wizard,
                'data': data,
                'is_preview': True,
            },
        )
        title = html.escape(data.get('title') or wizard.report_title or 'Report Preview')
        pdf_url = f'/lc_flow/report/pdf/{model_name}/{wizard_id}'
        xlsx_url = f'/lc_flow/report/xlsx/{model_name}/{wizard_id}'

        page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8"/>
    <meta name="viewport" content="width=device-width, initial-scale=1"/>
    <title>{title}</title>
    <style>
        * {{ box-sizing: border-box; }}
        body {{
            margin: 0;
            background: #e2e8f0;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            color: #0f172a;
        }}
        .preview-toolbar {{
            position: sticky;
            top: 0;
            z-index: 100;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            padding: 12px 24px;
            background: #0b1221;
            color: #ffffff;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.2);
        }}
        .preview-toolbar-title {{
            font-size: 15px;
            font-weight: 600;
        }}
        .preview-toolbar-actions {{
            display: flex;
            align-items: center;
            gap: 10px;
        }}
        .tb-btn {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 7px 14px;
            border-radius: 6px;
            font-size: 13px;
            font-weight: 600;
            text-decoration: none;
            cursor: pointer;
            border: 1px solid transparent;
        }}
        .tb-btn-print {{ background: #38bdf8; color: #082f49; }}
        .tb-btn-print:hover {{ background: #7dd3fc; }}
        .tb-btn-pdf {{ background: #ef4444; color: #ffffff; }}
        .tb-btn-pdf:hover {{ background: #dc2626; }}
        .tb-btn-xlsx {{ background: #22c55e; color: #052e16; }}
        .tb-btn-xlsx:hover {{ background: #4ade80; }}
        .preview-sheet-wrap {{
            padding: 24px;
            display: flex;
            justify-content: center;
        }}
        .preview-sheet {{
            width: 100%;
            max-width: 1280px;
            background: #ffffff;
            padding: 28px 32px;
            border-radius: 8px;
            box-shadow: 0 6px 24px rgba(15, 23, 42, 0.12);
            overflow-x: auto;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
        }}
        th, td {{
            border: 1px solid #cbd5e1;
        }}
        @media print {{
            body {{ background: #ffffff; }}
            .preview-toolbar {{ display: none !important; }}
            .preview-sheet-wrap {{ padding: 0; }}
            .preview-sheet {{
                max-width: 100%;
                box-shadow: none;
                border-radius: 0;
                padding: 0;
            }}
        }}
    </style>
</head>
<body>
    <div class="preview-toolbar">
        <div class="preview-toolbar-title">{title}</div>
        <div class="preview-toolbar-actions">
            <button type="button" class="tb-btn tb-btn-print" onclick="window.print()">Print</button>
            <a class="tb-btn tb-btn-pdf" href="{pdf_url}">Download PDF</a>
            <a class="tb-btn tb-btn-xlsx" href="{xlsx_url}">Export XLSX</a>
        </div>
    </div>
    <div class="preview-sheet-wrap">
        <div class="preview-sheet">
            {body_html}
        </div>
    </div>
</body>
</html>"""
        return request.make_response(
            page_html,
            headers=[('Content-Type', 'text/html; charset=utf-8')],
        )

    @http.route(
        '/lc_flow/report/pdf/<string:model_name>/<int:wizard_id>',
        type='http',
        auth='user',
        methods=['GET'],
    )
    def export_report_pdf(self, model_name, wizard_id, **kwargs):
        wizard = self._get_authorized_wizard(model_name, wizard_id)
        if not wizard:
            return request.not_found()

        report_action = request.env.ref(wizard._get_report_xmlid())
        wizard._apply_paperformat(report_action)
        pdf_bytes, _ = request.env['ir.actions.report']._render_qweb_pdf(
            report_action.report_name, res_ids=[wizard.id]
        )
        filename = wizard._get_xlsx_filename().replace('.xlsx', '.pdf')
        headers = [
            ('Content-Type', 'application/pdf'),
            ('Content-Length', str(len(pdf_bytes))),
            (
                'Content-Disposition',
                f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(filename)}",
            ),
        ]
        return request.make_response(pdf_bytes, headers=headers)

    @http.route(
        '/lc_flow/report/xlsx/<string:model_name>/<int:wizard_id>',
        type='http',
        auth='user',
        methods=['GET'],
    )
    def export_report_xlsx(self, model_name, wizard_id, **kwargs):
        wizard = self._get_authorized_wizard(model_name, wizard_id)
        if not wizard:
            return request.not_found()

        data = wizard._get_report_data()
        filename = wizard._get_xlsx_filename()

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        try:
            wizard._write_xlsx(workbook, data)
        finally:
            workbook.close()

        output.seek(0)
        xlsx_bytes = output.read()

        headers = [
            ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
            ('Content-Length', str(len(xlsx_bytes))),
            (
                'Content-Disposition',
                f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(filename)}",
            ),
        ]
        return request.make_response(xlsx_bytes, headers=headers)

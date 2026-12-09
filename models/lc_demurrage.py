from datetime import timedelta

from odoo import _, api, fields, models


class LcShipmentDemurrage(models.Model):
    """Port store-rent and shipping-line container detention free-time countdown."""

    _inherit = 'lc.shipment'

    port_free_days = fields.Integer(
        string='Port Free Days',
        default=4,
        tracking=True,
        help='Port store-rent free days (e.g. 4 days at Chattogram Port).',
    )
    container_free_days = fields.Integer(
        string='Container Free Days',
        default=14,
        tracking=True,
        help='Shipping line container detention free days per BL.',
    )
    container_count = fields.Integer(
        string='No. of Containers',
        default=1,
    )
    port_daily_rate_bdt = fields.Monetary(
        string='Port Daily Rate (BDT)',
        currency_field='company_currency_id',
        default=0.0,
    )
    container_daily_rate_bdt = fields.Monetary(
        string='Container Daily Rate (BDT)',
        currency_field='company_currency_id',
        default=0.0,
    )
    empty_container_return_date = fields.Date(
        string='Empty Container Returned',
        tracking=True,
    )
    actual_demurrage_bdt = fields.Monetary(
        string='Actual Demurrage / Detention (BDT)',
        currency_field='company_currency_id',
        tracking=True,
    )

    free_time_start_date = fields.Date(
        string='Free Time Start Date',
        compute='_compute_demurrage_dates',
        store=True,
    )
    port_last_free_date = fields.Date(
        string='Port Last Free Date',
        compute='_compute_demurrage_dates',
        store=True,
    )
    container_last_free_date = fields.Date(
        string='Container Last Free Date',
        compute='_compute_demurrage_dates',
        store=True,
    )
    port_days_remaining = fields.Integer(
        string='Port Days Left',
        compute='_compute_demurrage_live',
    )
    container_days_remaining = fields.Integer(
        string='Container Days Left',
        compute='_compute_demurrage_live',
    )
    demurrage_risk_level = fields.Selection(
        [
            ('none', 'Not Arrived'),
            ('safe', 'Safe'),
            ('warning', 'Expiring Soon'),
            ('critical', 'Critical / Overdue'),
            ('cleared', 'Cleared / Returned'),
        ],
        string='Demurrage Risk',
        compute='_compute_demurrage_risk_level',
        store=True,
        default='none',
    )
    estimated_demurrage_bdt = fields.Monetary(
        string='Est. Demurrage (BDT)',
        currency_field='company_currency_id',
        compute='_compute_demurrage_live',
    )
    demurrage_alert_summary = fields.Char(
        string='Demurrage Status',
        compute='_compute_demurrage_live',
    )

    @api.depends('actual_arrival_date', 'eta', 'port_free_days', 'container_free_days')
    def _compute_demurrage_dates(self):
        for rec in self:
            start = rec.actual_arrival_date or rec.eta
            rec.free_time_start_date = start
            if start and rec.port_free_days > 0:
                rec.port_last_free_date = start + timedelta(days=max(rec.port_free_days - 1, 0))
            else:
                rec.port_last_free_date = False
            if start and rec.container_free_days > 0:
                rec.container_last_free_date = start + timedelta(days=max(rec.container_free_days - 1, 0))
            else:
                rec.container_last_free_date = False

    def _eval_demurrage_metrics(self, today):
        self.ensure_one()
        port_left = (self.port_last_free_date - today).days if self.port_last_free_date else 0
        cont_left = (self.container_last_free_date - today).days if self.container_last_free_date else 0

        if self.state == 'cancelled':
            return port_left, cont_left, 'none', 0.0, _('Cancelled')

        port_done = self.state in ('cleared', 'received')
        cont_done = bool(self.empty_container_return_date) or self.state == 'received'
        if port_done and cont_done:
            return port_left, cont_left, 'cleared', 0.0, _('Port cleared & container returned')

        if not self.actual_arrival_date and self.state in ('draft', 'booked'):
            return port_left, cont_left, 'none', 0.0, _('Awaiting arrival')

        active_lefts = []
        parts = []
        est_cost = 0.0

        if self.port_last_free_date and not port_done:
            active_lefts.append(port_left)
            if port_left < 0:
                overdue = abs(port_left)
                est_cost += overdue * (self.port_daily_rate_bdt or 0.0)
                parts.append(_('Port: Overdue %sd (%s)') % (overdue, self.port_last_free_date))
            elif port_left == 0:
                parts.append(_('Port: Expires TODAY (%s)') % self.port_last_free_date)
            else:
                parts.append(_('Port: %sd left (%s)') % (port_left, self.port_last_free_date))

        if self.container_last_free_date and not cont_done:
            active_lefts.append(cont_left)
            if cont_left < 0:
                overdue = abs(cont_left)
                est_cost += overdue * max(self.container_count, 1) * (self.container_daily_rate_bdt or 0.0)
                parts.append(_('Container: Overdue %sd (%s)') % (overdue, self.container_last_free_date))
            elif cont_left == 0:
                parts.append(_('Container: Expires TODAY (%s)') % self.container_last_free_date)
            else:
                parts.append(_('Container: %sd left (%s)') % (cont_left, self.container_last_free_date))

        summary = ' | '.join(parts) if parts else _('No free-time dates set')
        if not active_lefts:
            risk = 'none'
        else:
            min_left = min(active_lefts)
            risk = 'critical' if min_left <= 0 else ('warning' if min_left <= 3 else 'safe')
        return port_left, cont_left, risk, est_cost, summary

    @api.depends(
        'state',
        'actual_arrival_date',
        'eta',
        'port_last_free_date',
        'container_last_free_date',
        'empty_container_return_date',
    )
    def _compute_demurrage_risk_level(self):
        today = fields.Date.context_today(self)
        for rec in self:
            _, _, risk, _, _ = rec._eval_demurrage_metrics(today)
            rec.demurrage_risk_level = risk

    @api.depends(
        'state',
        'actual_arrival_date',
        'eta',
        'port_last_free_date',
        'container_last_free_date',
        'empty_container_return_date',
        'port_daily_rate_bdt',
        'container_daily_rate_bdt',
        'container_count',
    )
    def _compute_demurrage_live(self):
        today = fields.Date.context_today(self)
        for rec in self:
            port_left, cont_left, _, est_cost, summary = rec._eval_demurrage_metrics(today)
            rec.port_days_remaining = port_left
            rec.container_days_remaining = cont_left
            rec.estimated_demurrage_bdt = est_cost
            rec.demurrage_alert_summary = summary

    @api.model
    def _cron_check_demurrage_alerts(self):
        """Daily cron to refresh demurrage risk levels and schedule alerts for expiring shipments."""
        active = self.search([
            ('state', 'in', ('in_transit', 'arrived', 'cleared')),
            ('empty_container_return_date', '=', False),
        ])
        active._compute_demurrage_risk_level()
        todo_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        today = fields.Date.context_today(self)
        for shp in active.filtered(lambda s: s.demurrage_risk_level in ('warning', 'critical')):
            summary = _('Demurrage Alert: %s') % shp.name
            existing = shp.activity_ids.filtered(lambda a: a.summary == summary)
            if not existing and todo_type:
                shp.activity_schedule(
                    act_type_id=todo_type.id,
                    date_deadline=today,
                    summary=summary,
                    note=shp.demurrage_alert_summary or _('Port or Container free time expiring soon.'),
                )

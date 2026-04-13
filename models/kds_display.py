import uuid
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class KdsDisplay(models.Model):
    _name = 'kds.display'
    _description = 'KDS Display Device'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name asc'

    # ── Identity ─────────────────────────────────────────────────────────────
    name = fields.Char(string='Display Name', required=True, tracking=True)
    location = fields.Selection(
        selection=[
            ('hot_kitchen',  'Hot Kitchen'),
            ('cold_kitchen', 'Cold Kitchen'),
            ('bar',          'Bar'),
            ('pastry',       'Pastry'),
            ('grill',        'Grill Station'),
            ('other',        'Other'),
        ],
        string='Station / Location', required=True, default='hot_kitchen',
        tracking=True,
    )

    # ── Network ───────────────────────────────────────────────────────────────
    ip_address = fields.Char(string='IP Address', required=True, tracking=True)
    port = fields.Integer(string='Port', required=True, default=8069, tracking=True)
    access_token = fields.Char(
        string='Access Token', copy=False, readonly=True,
        default=lambda self: str(uuid.uuid4()),
    )

    # ── Display settings ──────────────────────────────────────────────────────
    warning_minutes = fields.Integer(
        string='Warning After (min)', default=10,
        help='Orders older than this will show a yellow warning.',
    )
    critical_minutes = fields.Integer(
        string='Critical After (min)', default=20,
        help='Orders older than this will show a red alert.',
    )
    auto_clear = fields.Boolean(
        string='Auto-clear Completed Orders', default=False,
    )
    auto_clear_minutes = fields.Integer(
        string='Clear After (min)', default=5,
        help='Minutes after completion before auto-clearing from display.',
    )

    # ── Relations ─────────────────────────────────────────────────────────────
    order_ids = fields.One2many('kds.order', 'display_id', string='Orders')
    active = fields.Boolean(default=True)
    notes = fields.Text(string='Notes')

    # ── Computed ──────────────────────────────────────────────────────────────
    order_count = fields.Integer(
        string='Total Orders', compute='_compute_order_count', store=True,
    )
    active_order_count = fields.Integer(
        string='Active Orders', compute='_compute_order_count', store=True,
    )
    avg_prep_seconds = fields.Integer(
        string='Avg Prep Time (s)', compute='_compute_avg_prep',
    )
    avg_prep_display = fields.Char(
        string='Avg Prep Time', compute='_compute_avg_prep',
    )

    @api.depends('order_ids', 'order_ids.state')
    def _compute_order_count(self):
        for rec in self:
            rec.order_count = len(rec.order_ids)
            rec.active_order_count = len(
                rec.order_ids.filtered(lambda o: o.state in ('pending', 'in_progress'))
            )

    def _compute_avg_prep(self):
        for rec in self:
            done = rec.order_ids.filtered(
                lambda o: o.state == 'done' and o.prep_duration_seconds > 0
            )
            if done:
                avg = sum(done.mapped('prep_duration_seconds')) / len(done)
                rec.avg_prep_seconds = int(avg)
                mins, secs = divmod(int(avg), 60)
                rec.avg_prep_display = f'{mins}m {secs:02d}s'
            else:
                rec.avg_prep_seconds = 0
                rec.avg_prep_display = '—'

    # ── Constraints ───────────────────────────────────────────────────────────
    @api.constrains('port')
    def _check_port(self):
        for rec in self:
            if not (1 <= rec.port <= 65535):
                raise ValidationError('Port must be between 1 and 65535.')

    @api.constrains('warning_minutes', 'critical_minutes')
    def _check_thresholds(self):
        for rec in self:
            if rec.warning_minutes >= rec.critical_minutes:
                raise ValidationError(
                    'Critical threshold must be greater than warning threshold.'
                )

    # ── Actions ───────────────────────────────────────────────────────────────
    def action_view_active_orders(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'Orders — {self.name}',
            'res_model': 'kds.order',
            'view_mode': 'list,kanban,form',
            'domain': [('display_id', '=', self.id), ('state', 'in', ('pending', 'in_progress'))],
            'context': {'default_display_id': self.id},
        }

    def action_view_all_orders(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'All Orders — {self.name}',
            'res_model': 'kds.order',
            'view_mode': 'list,form',
            'domain': [('display_id', '=', self.id)],
            'context': {'default_display_id': self.id},
        }

    def action_regenerate_token(self):
        for rec in self:
            rec.access_token = str(uuid.uuid4())

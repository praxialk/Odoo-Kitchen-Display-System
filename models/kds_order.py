from odoo import api, fields, models
from odoo.exceptions import UserError


class KdsOrder(models.Model):
    _name = 'kds.order'
    _description = 'Kitchen Display Order'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'received_at asc'
    _rec_name = 'name'

    # ── Identity ─────────────────────────────────────────────────────────────
    name = fields.Char(
        string='Order Ref', required=True, copy=False,
        readonly=True, default='New', tracking=True,
    )
    order_reference = fields.Char(
        string='Source Order', tracking=True,
        help='External reference, e.g. POS order number or table ticket.',
    )
    table_number = fields.Char(string='Table', tracking=True)
    waiter = fields.Char(string='Waiter / Server', tracking=True)
    customer_note = fields.Text(string='Customer Note')
    priority = fields.Selection(
        selection=[('0', 'Normal'), ('1', 'Urgent')],
        string='Priority', default='0', tracking=True,
    )

    # ── Relations ─────────────────────────────────────────────────────────────
    display_id = fields.Many2one(
        'kds.display', string='Display Device',
        required=True, ondelete='cascade', tracking=True, index=True,
    )
    line_ids = fields.One2many('kds.order.line', 'order_id', string='Items')

    # ── State machine ─────────────────────────────────────────────────────────
    state = fields.Selection(
        selection=[
            ('pending',     'Pending'),
            ('in_progress', 'In Progress'),
            ('done',        'Done'),
            ('cancelled',   'Cancelled'),
        ],
        string='Status', default='pending', required=True,
        copy=False, tracking=True,
    )

    # ── Timestamps ────────────────────────────────────────────────────────────
    received_at = fields.Datetime(
        string='Received At', default=fields.Datetime.now, readonly=True,
    )
    started_at = fields.Datetime(string='Started At', readonly=True, copy=False)
    completed_at = fields.Datetime(string='Completed At', readonly=True, copy=False)

    # ── Computed ──────────────────────────────────────────────────────────────
    elapsed_seconds = fields.Integer(
        string='Elapsed (s)', compute='_compute_elapsed', store=False,
    )
    elapsed_display = fields.Char(
        string='Elapsed', compute='_compute_elapsed',
    )
    prep_duration_seconds = fields.Integer(
        string='Prep Duration (s)', compute='_compute_prep_duration', store=True,
    )
    alert_level = fields.Selection(
        selection=[('normal', 'Normal'), ('warning', 'Warning'), ('critical', 'Critical')],
        string='Alert', compute='_compute_alert_level', store=False,
    )
    line_count = fields.Integer(
        string='Items', compute='_compute_line_counts', store=True,
    )
    done_line_count = fields.Integer(
        string='Done', compute='_compute_line_counts', store=True,
    )
    progress = fields.Char(
        string='Progress', compute='_compute_line_counts',
    )

    # ─────────────────────────────────────────────────────────────────────────
    # ORM
    # ─────────────────────────────────────────────────────────────────────────

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code('kds.order') or 'New'
                )
        return super().create(vals_list)

    # ─────────────────────────────────────────────────────────────────────────
    # Computed
    # ─────────────────────────────────────────────────────────────────────────

    def _compute_elapsed(self):
        now = fields.Datetime.now()
        for rec in self:
            if not rec.received_at:
                rec.elapsed_seconds = 0
                rec.elapsed_display = '—'
                continue
            if rec.state in ('done', 'cancelled') and rec.completed_at:
                secs = int((rec.completed_at - rec.received_at).total_seconds())
            else:
                secs = int((now - rec.received_at).total_seconds())
            rec.elapsed_seconds = secs
            mins, s = divmod(max(secs, 0), 60)
            rec.elapsed_display = f'{mins}:{s:02d}'

    @api.depends('started_at', 'completed_at')
    def _compute_prep_duration(self):
        for rec in self:
            if rec.started_at and rec.completed_at:
                rec.prep_duration_seconds = int(
                    (rec.completed_at - rec.started_at).total_seconds()
                )
            else:
                rec.prep_duration_seconds = 0

    def _compute_alert_level(self):
        now = fields.Datetime.now()
        for rec in self:
            if rec.state in ('done', 'cancelled') or not rec.received_at:
                rec.alert_level = 'normal'
                continue
            mins_elapsed = (now - rec.received_at).total_seconds() / 60
            crit = rec.display_id.critical_minutes or 20
            warn = rec.display_id.warning_minutes or 10
            if mins_elapsed >= crit:
                rec.alert_level = 'critical'
            elif mins_elapsed >= warn:
                rec.alert_level = 'warning'
            else:
                rec.alert_level = 'normal'

    @api.depends('line_ids', 'line_ids.state')
    def _compute_line_counts(self):
        for rec in self:
            total = len(rec.line_ids)
            done = len(rec.line_ids.filtered(lambda l: l.state == 'done'))
            rec.line_count = total
            rec.done_line_count = done
            rec.progress = f'{done}/{total}' if total else '0/0'

    # ─────────────────────────────────────────────────────────────────────────
    # State transitions
    # ─────────────────────────────────────────────────────────────────────────

    def action_start(self):
        for rec in self:
            if rec.state != 'pending':
                raise UserError('Only pending orders can be started.')
            rec.state = 'in_progress'
            rec.started_at = fields.Datetime.now()
            rec.line_ids.filtered(lambda l: l.state == 'pending').action_start_line()

    def action_complete(self):
        for rec in self:
            if rec.state not in ('pending', 'in_progress'):
                raise UserError('Order cannot be completed from its current state.')
            now = fields.Datetime.now()
            rec.state = 'done'
            rec.completed_at = now
            if not rec.started_at:
                rec.started_at = now
            rec.line_ids.filtered(
                lambda l: l.state != 'done'
            ).action_done_line()

    def action_cancel(self):
        for rec in self:
            if rec.state == 'done':
                raise UserError('Completed orders cannot be cancelled.')
            rec.state = 'cancelled'
            rec.completed_at = fields.Datetime.now()

    def action_reset(self):
        for rec in self:
            rec.write({
                'state': 'pending',
                'started_at': False,
                'completed_at': False,
            })
            rec.line_ids.write({
                'state': 'pending',
                'started_at': False,
                'completed_at': False,
            })

    # Called automatically when all lines are done
    def _auto_complete_if_all_done(self):
        for rec in self:
            if rec.state == 'in_progress' and rec.line_ids and all(
                l.state == 'done' for l in rec.line_ids
            ):
                rec.action_complete()

from odoo import api, fields, models


class KdsOrderLine(models.Model):
    _name = 'kds.order.line'
    _description = 'KDS Order Line'
    _order = 'sequence asc, id asc'

    # ── Relations ─────────────────────────────────────────────────────────────
    order_id = fields.Many2one(
        'kds.order', string='Order',
        required=True, ondelete='cascade', index=True,
    )
    display_id = fields.Many2one(
        'kds.display', string='Display',
        related='order_id.display_id', store=True, index=True,
    )

    # ── Product ───────────────────────────────────────────────────────────────
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one(
        'product.product', string='Product',
        required=True, ondelete='restrict',
    )
    product_name = fields.Char(
        string='Item Name', required=True,
        help='Stored copy; survives product renames.',
    )
    product_image = fields.Image(
        string='Image', max_width=128, max_height=128,
        help='Snapshot taken at order time.',
    )
    quantity = fields.Float(string='Qty', default=1.0, digits=(10, 2))
    uom_name = fields.Char(string='Unit', related='product_id.uom_id.name', readonly=True)
    customer_note = fields.Char(string='Note')

    # ── State ─────────────────────────────────────────────────────────────────
    state = fields.Selection(
        selection=[
            ('pending',     'Pending'),
            ('in_progress', 'In Progress'),
            ('done',        'Done'),
        ],
        string='Status', default='pending', required=True,
    )
    started_at = fields.Datetime(string='Started At', readonly=True, copy=False)
    completed_at = fields.Datetime(string='Done At', readonly=True, copy=False)
    prep_duration_seconds = fields.Integer(
        string='Prep (s)', compute='_compute_prep_duration', store=True,
    )

    # ─────────────────────────────────────────────────────────────────────────
    # ORM
    # ─────────────────────────────────────────────────────────────────────────

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('product_id') and not vals.get('product_name'):
                product = self.env['product.product'].browse(vals['product_id'])
                vals['product_name'] = product.display_name
            if vals.get('product_id') and not vals.get('product_image'):
                product = self.env['product.product'].browse(vals['product_id'])
                vals['product_image'] = product.image_128
        return super().create(vals_list)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.product_name = self.product_id.display_name
            self.product_image = self.product_id.image_128

    # ─────────────────────────────────────────────────────────────────────────
    # Computed
    # ─────────────────────────────────────────────────────────────────────────

    @api.depends('started_at', 'completed_at')
    def _compute_prep_duration(self):
        for rec in self:
            if rec.started_at and rec.completed_at:
                rec.prep_duration_seconds = int(
                    (rec.completed_at - rec.started_at).total_seconds()
                )
            else:
                rec.prep_duration_seconds = 0

    # ─────────────────────────────────────────────────────────────────────────
    # State transitions
    # ─────────────────────────────────────────────────────────────────────────

    def action_start_line(self):
        now = fields.Datetime.now()
        for rec in self.filtered(lambda l: l.state == 'pending'):
            rec.write({'state': 'in_progress', 'started_at': now})
        # Auto-start the parent order if still pending
        orders = self.mapped('order_id').filtered(lambda o: o.state == 'pending')
        if orders:
            orders.write({'state': 'in_progress', 'started_at': now})

    def action_done_line(self):
        now = fields.Datetime.now()
        for rec in self.filtered(lambda l: l.state != 'done'):
            if not rec.started_at:
                rec.started_at = now
            rec.write({'state': 'done', 'completed_at': now})
        # Check if all lines done → auto-complete the order
        self.mapped('order_id')._auto_complete_if_all_done()

    def action_undo_line(self):
        for rec in self.filtered(lambda l: l.state == 'done'):
            rec.write({
                'state': 'in_progress',
                'completed_at': False,
            })

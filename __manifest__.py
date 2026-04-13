{
    'name': 'Kitchen Display System',
    'version': '19.0.1.0.0',
    'category': 'Point of Sale',
    'summary': 'Real-time kitchen order display with device management and preparation time tracking',
    'description': """
Kitchen Display System (KDS)
============================
A digital display system to track and manage kitchen orders in real-time,
replacing manual coordination between front-of-house and kitchen operations.

Features:
---------
* Display device configuration (IP, Port, Location)
* Kitchen order lifecycle: Pending → In Progress → Done
* Per-line item tracking with product image snapshots
* Preparation time tracking with warning/critical alerts
* Multiple kitchen stations support
* Role-based access (KDS User / KDS Manager)
* Chatter & activity support on display devices
    """,
    'author': 'Pravinda Liyanage',
    'license': 'LGPL-3',
    'depends': ['product', 'mail'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/sequence_data.xml',
        'views/kds_display_views.xml',
        'views/kds_order_views.xml',
        'views/menus.xml',
    ],
    'images': ['static/description/icon.png'],
    'installable': True,
    'application': True,
    'auto_install': False,
}

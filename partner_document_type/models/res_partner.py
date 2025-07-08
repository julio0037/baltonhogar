from odoo import models, fields

class ResPartner(models.Model):
    _inherit = 'res.partner'

    person_type = fields.Selection([
        ('natural', 'Natural Person'),
        ('juridical', 'Juridical Person')
    ], string='Tipo de Persona')

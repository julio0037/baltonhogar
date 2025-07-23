from odoo import models, fields

class ResPartner(models.Model):
    _inherit = 'res.partner'

    person_type = fields.Selection([
        ('natural', 'Natural Person'),
        ('juridical', 'Juridical Person')
    ], string='Tipo de Persona')
    document_type_id = fields.Many2one(
        'res.partner.document.type',
        string='Tipo de Documento')
    firstname = fields.Char(string="First Name")
    lastname = fields.Char(string="Last Name")
    othernames = fields.Char()
    lastname2 = fields.Char()
    identification_document = fields.Char("ID Document")
 
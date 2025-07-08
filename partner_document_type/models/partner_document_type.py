from odoo import models, fields

class ResPartnerDocumentType(models.Model):
    _name = 'res.partner.document.type'
    _description = 'Tipo de Documento de Partner'

    name = fields.Char(string='Nombre', required=True)
    code = fields.Char(string='Código', required=True)
    active = fields.Boolean(default=True)

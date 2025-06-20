# -*- coding: utf-8 -*-
from odoo import models, api

class ResPartner(models.Model):
    _inherit = 'res.partner'
    
    @api.model
    def create(self, vals):
        """Prevenir copia de firstname a lastname en creación"""
        # Si viene firstname pero no lastname, poner lastname vacío
        if 'firstname' in vals and 'lastname' not in vals:
            vals['lastname'] = ''
        
        # Crear el partner
        partner = super(ResPartner, self).create(vals)
        
        # Doble verificación: si lastname quedó igual a firstname, limpiarlo
        if partner.firstname and partner.lastname == partner.firstname:
            partner.sudo().lastname = ''
        
        return partner
    
    def write(self, vals):
        """Prevenir copia de firstname a lastname en actualización"""
        # Si se actualiza firstname sin tocar lastname
        if 'firstname' in vals and 'lastname' not in vals:
            # Agregar lastname actual a vals para mantenerlo
            for record in self:
                vals['lastname'] = record.lastname or ''
        
        return super(ResPartner, self).write(vals)
    
    @api.onchange('firstname')
    def _onchange_firstname_no_copy(self):
        """Prevenir copia en el formulario"""
        # Si lastname se puso igual a firstname, vaciarlo
        if self.firstname and self.lastname == self.firstname:
            self.lastname = False
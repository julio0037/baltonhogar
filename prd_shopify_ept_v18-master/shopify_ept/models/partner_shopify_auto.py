# -*- coding: utf-8 -*-
from odoo import api, models
from odoo.exceptions import ValidationError
import re, logging
_logger = logging.getLogger(__name__)

_EMAIL_RGX = re.compile(r"\s+", flags=re.U)

class ResPartner(models.Model):
    _inherit = "res.partner"

    def _normalize_email(self, email):
        if not email:
            return False
        return re.sub(_EMAIL_RGX, '', email.strip().lower())

    def _split_names(self, customer_json):
        first = (customer_json.get('first_name') or '').strip()
        other = (customer_json.get('second_name') or '').strip()
        last = (customer_json.get('last_name') or '').strip()
        parts = [first]
        if other:
            parts.append(other)
        if last:
            parts.extend(last.split())
        full_name = ' '.join(parts)
        surnames = parts[2:] if len(parts) > 2 else []
        return full_name, first, other, surnames

    def _get_cc_doc_type_id(self):
        rec = self.env['res.partner.document.type'].search(
            [('name', 'ilike', 'Cédula de Ciudadanía')], limit=1
        )
        return rec.id or False

    def _propagate_id_number(self, partner, number):
        """
        Intenta asignar identification_document sin romper unicidad.
        """
        try:
            partner.sudo().write({'identification_document': number})
        except ValidationError:
            _logger.info("Skipping identification_document %s for partner %s, duplicate detected", number, partner.id)

    @api.model
    def shopify_find_or_create(self, customer_json):
        """
        Importa o actualiza un partner desde Shopify, sincronizando VAT o CIIU.
        """
        email = self._normalize_email(customer_json.get('email'))
        vat = (customer_json.get('vat') or '').strip()
        partner = None
        if email:
            partner = self.search([('email', 'ilike', email)], limit=1)
        if not partner and vat:
            partner = self.search([('identification_document', '=', vat)], limit=1)

        full, first, other, surnames = self._split_names(customer_json)
        base_vals = {
            'name': full,
            'firstname': first,
            'othername': other,
            'phone': customer_json.get('phone'),
            'person_type': '2',
            'document_type_id': self._get_cc_doc_type_id(),
        }
        if surnames:
            base_vals['lastname'] = surnames[0]
            if len(surnames) > 1:
                base_vals['lastname2'] = surnames[1]

        if partner:
            partner.write(base_vals)
            self._propagate_id_number(partner, vat)
            return partner
        else:
            new_partner = super(ResPartner, self).create(dict(base_vals, vat=vat))
            self._propagate_id_number(new_partner, vat)
            return new_partner

    @api.model
    def create(self, vals):
        #vals.setdefault('person_type', '2')
        #vals.setdefault('document_type_id', self._get_cc_doc_type_id())
        rec = super(ResPartner, self).create(vals)
        # Propagar VAT
        if rec.vat:
            self._propagate_id_number(rec, rec.vat)
        return rec

    def write(self, vals):
        #vals['person_type'] = '2'
        #vals['document_type_id'] = self._get_cc_doc_type_id()
        res = super(ResPartner, self).write(vals)
        if 'ciiu' in vals or 'vat' in vals:
            for partner in self:
                number = partner.vat or ''
                self._propagate_id_number(partner, number)
        return res

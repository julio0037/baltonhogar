# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import ValidationError
import logging

_logger = logging.getLogger(__name__)


class ShopifyResPartnerEpt(models.Model):
    _name = "shopify.res.partner.ept"
    _description = "Shopify Res Partner"

    partner_id = fields.Many2one("res.partner", ondelete="cascade")
    shopify_instance_id = fields.Many2one("shopify.instance.ept", "Instances")
    shopify_customer_id = fields.Char()
    
    @api.model
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if rec.partner_id and rec.shopify_customer_id:
                rec.partner_id.write({
                    "shopify_id": str(rec.shopify_customer_id),
                    "shopify_customer": True,
                })
        return records
        
    def _get_shopify_customer_name_from_queue(self, queue_line):
        """
        Obtiene el nombre desde el campo Shopify Customer Name del queue line
        Este campo contiene el nombre limpio desde Shopify
        """
        if not queue_line:
            return None
        
        try:
            # Agregar logging para debug
            _logger.info(f"=== DEBUG QUEUE LINE ===")
            _logger.info(f"Queue Line Model: {queue_line._name}")
            _logger.info(f"Queue Line ID: {queue_line.id}")
            
            # Buscar en los campos más comunes donde podría estar el Shopify Customer Name
            possible_fields = [
                'customer_name', 'shopify_customer_name', 'name', 
                'order_customer', 'order_data', 'shopify_data'
            ]
            
            for field_name in possible_fields:
                if hasattr(queue_line, field_name):
                    field_value = getattr(queue_line, field_name, None)
                    if field_value and isinstance(field_value, str) and len(field_value.strip()) > 3:
                        _logger.info(f"*** ENCONTRADO en {field_name}: '{field_value}'")
                        return field_value.strip()
            
            # Si el queue_line tiene un campo que apunte al order
            if hasattr(queue_line, 'shopify_order_data_queue_line_id'):
                order_line = queue_line.shopify_order_data_queue_line_id
                if order_line and hasattr(order_line, 'order_data'):
                    try:
                        import json
                        order_data = json.loads(order_line.order_data) if isinstance(order_line.order_data, str) else order_line.order_data
                        customer_name = order_data.get('customer_name') or order_data.get('order_customer')
                        if customer_name:
                            _logger.info(f"*** ENCONTRADO en order_data: '{customer_name}'")
                            return customer_name.strip()
                    except:
                        pass
            
            _logger.info("=== FIN DEBUG - NO ENCONTRADO ===")
            return None
            
        except Exception as e:
            _logger.error(f"Error al obtener nombre desde queue_line: {str(e)}")
            return None
    
    def _parse_odoo_name_fields(self, full_name):
        """
        Divide un nombre completo en los 4 campos de Odoo:
        firstname, othernames, lastname, lastname2
        
        Ejemplos:
        - "Paula Tatiana Gutiérrez Arias" → firstname="Paula", othernames="Tatiana", lastname="Gutiérrez", lastname2="Arias"
        - "Dayron Enrique Romero Ruiz" → firstname="Dayron", othernames="Enrique", lastname="Romero", lastname2="Ruiz"
        - "Dayron Romero" → firstname="Dayron", othernames="", lastname="Romero", lastname2=""
        """
        if not full_name or not full_name.strip():
            return "", "", "", ""
        
        name_parts = full_name.strip().split()
        firstname = ""
        othernames = ""
        lastname = ""
        lastname2 = ""
        
        if len(name_parts) == 1:
            # Solo un nombre: "Paula"
            firstname = name_parts[0]
        elif len(name_parts) == 2:
            # Nombre y apellido: "Dayron Romero"
            firstname = name_parts[0]
            lastname = name_parts[1]
        elif len(name_parts) == 3:
            # Tres partes: "Paula Tatiana Gutiérrez"
            # Asumir nombre + othernames + apellido
            firstname = name_parts[0]
            othernames = name_parts[1]
            lastname = name_parts[2]
        elif len(name_parts) == 4:
            # Cuatro partes: "Paula Tatiana Gutiérrez Arias"
            # nombre1 + nombre2 + apellido1 + apellido2
            firstname = name_parts[0]
            othernames = name_parts[1]
            lastname = name_parts[2]
            lastname2 = name_parts[3]
        elif len(name_parts) > 4:
            # Más de 4 partes: tomar las primeras 2 como nombres y las últimas 2 como apellidos
            firstname = name_parts[0]
            othernames = " ".join(name_parts[1:-2])
            lastname = name_parts[-2] if len(name_parts) >= 2 else ""
            lastname2 = name_parts[-1]
        
        _logger.info(f"Nombre '{full_name}' parseado como: firstname='{firstname}', othernames='{othernames}', lastname='{lastname}', lastname2='{lastname2}'")
        return firstname, othernames, lastname, lastname2

    def _get_nit_identification_type_id(self):
        """Obtiene el ID del tipo de identificación NIT"""
        # Para l10n_latam.identification.type el NIT es ID 4
        return 5
    
    def _get_nit_document_type_id(self):
        """Obtiene el ID del tipo de documento NIT"""
        # Para res.partner.document.type el NIT es ID 6
        return 6
    
    def _get_no_responsable_iva_fiscal_position_id(self):
        """Obtiene el ID de la posición fiscal 'No Responsable del IVA'"""
        # ID confirmado para "No Responsable del IVA"
        return 2
        """
        Establece el document_type_id usando SQL directo
        Como último recurso cuando el campo no se puede establecer normalmente
        """
        try:
            self.env.cr.execute("""
                UPDATE res_partner 
                SET document_type_id = %s 
                WHERE id = %s
            """, (doc_type_id, partner_id))
            self.env.cr.commit()
            _logger.info(f"document_type_id establecido a {doc_type_id} para partner {partner_id} usando SQL")
            return True
        except Exception as e:
            _logger.error(f"Error al establecer document_type_id mediante SQL: {str(e)}")
            return False
    
    def _clean_document_number(self, doc_number):
        """Limpia y normaliza el número de documento"""
        if not doc_number:
            return ""
        # Remover caracteres no alfanuméricos
        import re
        return re.sub(r'[^\w]', '', str(doc_number).strip())
    
    def _find_partner_with_document(self, document):
        """Busca un partner con el documento especificado incluyendo archivados"""
        if not document:
            return False
            
        cleaned_doc = self._clean_document_number(document)
        if not cleaned_doc:
            return False
            
        # Primero buscar exacto
        partner = self.env['res.partner'].with_context(active_test=False).search([
            '|',
            ('identification_document', '=', document),
            ('vat', '=', document)
        ], limit=1)
        
        if partner:
            return partner
            
        # Buscar versión limpia
        partner = self.env['res.partner'].with_context(active_test=False).search([
            '|',
            ('identification_document', '=', cleaned_doc),
            ('vat', '=', cleaned_doc)
        ], limit=1)
        
        return partner
    
    def _find_best_partner_match(self, name, email, identification_document=None):
        """
        Busca el mejor partner coincidente, priorizando el que tenga más información
        """
        partner_obj = self.env['res.partner']
        
        # Crear dominio de búsqueda base
        domain = ['|', ('active', '=', True), ('active', '=', False)]
        
        # Buscar por diferentes criterios
        candidates = partner_obj.browse()
        
        # 1. Buscar por documento si existe
        if identification_document:
            doc_partners = partner_obj.with_context(active_test=False).search([
                '|',
                ('identification_document', '=', identification_document),
                ('vat', '=', identification_document)
            ])
            candidates |= doc_partners
        
        # 2. Buscar por email si existe
        if email:
            email_partners = partner_obj.with_context(active_test=False).search([
                ('email', '=', email)
            ])
            candidates |= email_partners
        
        # 3. Buscar por nombre exacto
        if name:
            name_partners = partner_obj.with_context(active_test=False).search([
                ('name', '=', name)
            ])
            candidates |= name_partners
            
            # Buscar nombres similares (sin espacios extra, case insensitive)
            name_normalized = ' '.join(name.split()).lower()
            similar_partners = partner_obj.with_context(active_test=False).search([])
            for p in similar_partners:
                if p.name and ' '.join(p.name.split()).lower() == name_normalized:
                    candidates |= p
        
        if not candidates:
            return False
        
        # Si solo hay uno, retornarlo
        if len(candidates) == 1:
            return candidates[0]
        
        # Si hay múltiples, elegir el mejor basado en completitud de datos
        def calculate_score(partner):
            score = 0
            # Dar más puntos a campos importantes
            if partner.email:
                score += 10
            if partner.identification_document or partner.vat:
                score += 10
            if partner.category_id:
                score += 5
            if partner.street or partner.street2:
                score += 5
            if partner.phone:
                score += 3
            if partner.city:
                score += 2
            if partner.state_id:
                score += 2
            if partner.country_id:
                score += 2
            if partner.is_shopify_customer:
                score += 5
            if partner.active:
                score += 3
            return score
        
        # Ordenar por puntaje y retornar el mejor
        sorted_candidates = sorted(candidates, key=calculate_score, reverse=True)
        best_partner = sorted_candidates[0]
        
        # Si hay duplicados menos completos, desactivarlos
        for partner in sorted_candidates[1:]:
            if partner.active and not partner.email and not partner.identification_document:
                _logger.info(f"Desactivando partner duplicado menos completo: {partner.name} (ID: {partner.id})")
                partner.active = False
        
        return best_partner

    def shopify_create_contact_partner(self, vals, instance, queue_line):
        """
        Create or update a contact from Shopify JSON.
        USANDO EL CAMPO SHOPIFY CUSTOMER NAME Y LOS 4 CAMPOS DE ODOO
        """
        partner_obj = self.env["res.partner"]
        common_log_line_obj = self.env["common.log.lines.ept"]
        
        try:
            # Extraer datos del JSON
            shopify_customer_id = vals.get("id", False)
            first_name = vals.get("first_name", "")
            last_name = vals.get("last_name", "")
            email = vals.get("email", "")
            
            # PRIORIDAD 1: Intentar obtener desde Shopify Customer Name del queue_line
            shopify_customer_name = self._get_shopify_customer_name_from_queue(queue_line)
            
            # PRIORIDAD 2: Buscar en el JSON de vals
            if not shopify_customer_name:
                if vals.get("customer_name"):
                    shopify_customer_name = vals.get("customer_name")
                elif vals.get("name"):
                    shopify_customer_name = vals.get("name")
                elif vals.get("display_name"):
                    shopify_customer_name = vals.get("display_name")
            
            # Determinar nombre final y campos individuales
            if shopify_customer_name and shopify_customer_name.strip():
                name = shopify_customer_name.strip()
                firstname, othernames, lastname, lastname2 = self._parse_odoo_name_fields(name)
                _logger.info(f"Usando Shopify Customer Name: '{name}'")
            else:
                # Fallback: usar first_name y last_name
                name = f"{first_name} {last_name}".strip() or email
                firstname = first_name
                othernames = ""
                lastname = last_name
                lastname2 = ""
                _logger.info(f"Usando fallback first_name/last_name: '{name}'")
            
            _logger.info(f"Procesando cliente Shopify ID: {shopify_customer_id}, Email: {email}, Nombre final: '{name}'")
            
            # Validar datos mínimos
            if not (name or email):
                message = "Missing name/email in Shopify customer JSON"
                _logger.warning(message)
                common_log_line_obj.create_common_log_line_ept(
                    shopify_instance_id=instance.id,
                    module="shopify_ept",
                    message=message,
                    model_name='res.partner',
                    shopify_customer_data_queue_line_id=queue_line.id if queue_line else False
                )
                return False
            
            # Categorías
            valid_category_ids = []
            for tag in vals.get("tags", "").split(","):
                if tag.strip():
                    category = self.env["res.partner.category"].search([("name", "=", tag.strip())], limit=1)
                    if category:
                        valid_category_ids.append(category.id)
            
            # Obtener documento de identificación
            identification_document = None
            if vals.get('default_address') and vals['default_address'].get('company'):
                identification_document = str(vals['default_address']['company']).strip()
            elif vals.get('addresses') and vals['addresses'] and vals['addresses'][0].get('company'):
                identification_document = str(vals['addresses'][0]['company']).strip()
            elif vals.get('company'):
                identification_document = str(vals.get('company')).strip()
            
            _logger.info(f"Documento encontrado: {identification_document}")
            
            # Buscar el mejor partner coincidente
            partner = self._find_best_partner_match(name, email, identification_document)
            
            if partner:
                _logger.info(f"Partner encontrado: {partner.name} (ID: {partner.id}, Activo: {partner.active})")
                if not partner.active:
                    partner.active = True
                    _logger.info(f"Partner reactivado: {partner.name}")
            
            # Preparar valores de actualización/creación
            nit_id_type = self._get_nit_identification_type_id()
            nit_doc_type = self._get_nit_document_type_id()
            no_responsable_iva_id = self._get_no_responsable_iva_fiscal_position_id()
            
            partner_vals = {
                "is_shopify_customer": True,
                "category_id": [(6, 0, valid_category_ids)],
            }
            
            # IMPORTANTE: Establecer los 4 campos de nombre de Odoo
            # NO establecer 'name' directamente, deja que Odoo lo compute
            if firstname:
                partner_vals["firstname"] = firstname
            if othernames:
                partner_vals["othernames"] = othernames
            if lastname:
                partner_vals["lastname"] = lastname
            if lastname2:
                partner_vals["lastname2"] = lastname2
            
            # Solo establecer los tipos de identificación si se encontraron
            if nit_id_type:
                partner_vals["l10n_latam_identification_type_id"] = nit_id_type
            if nit_doc_type:
                partner_vals["document_type_id"] = nit_doc_type
            if no_responsable_iva_id:
                partner_vals["property_account_position_id"] = no_responsable_iva_id
            
            # Verificar si ya existe un vínculo con Shopify
            existing_shopify = self.search([
                ('shopify_customer_id', '=', shopify_customer_id),
                ('shopify_instance_id', '=', instance.id)
            ], limit=1)
            
            if partner:
                # Actualizar partner existente
                update_vals = {}
                
                # Solo actualizar nombres si están vacíos
                if firstname and not partner.firstname:
                    update_vals["firstname"] = firstname
                if othernames and not partner.othernames:
                    update_vals["othernames"] = othernames
                if lastname and not partner.lastname:
                    update_vals["lastname"] = lastname
                if lastname2 and not partner.lastname2:
                    update_vals["lastname2"] = lastname2
                
                if email and not partner.email:
                    update_vals["email"] = email
                
                # Actualizar documento si no tiene uno
                if identification_document and not partner.identification_document and not partner.vat:
                    duplicate = self._find_partner_with_document(identification_document)
                    if not duplicate or duplicate.id == partner.id:
                        update_vals.update({
                            "identification_document": identification_document,
                            "vat": identification_document
                        })
                    else:
                        _logger.warning(f"No se puede asignar documento {identification_document} porque ya existe en {duplicate.name}")
                
                # Agregar otros campos de partner_vals
                update_vals.update(partner_vals)
                
                if update_vals:
                    partner.write(update_vals)
                
                # Establecer document_type_id después de la escritura
                if nit_doc_type and partner.document_type_id != nit_doc_type:
                    try:
                        partner.with_context(skip_validation=True).write({'document_type_id': nit_doc_type})
                    except:
                        self._set_document_type_id_sql(partner.id, nit_doc_type)
                
                # Crear o actualizar vínculo con Shopify
                if existing_shopify:
                    if existing_shopify.partner_id.id != partner.id:
                        existing_shopify.partner_id = partner
                else:
                    self.create({
                        "shopify_customer_id": shopify_customer_id,
                        "shopify_instance_id": instance.id,
                        "partner_id": partner.id,
                    })
                    
            else:
                # Crear nuevo partner
                partner_vals.update({
                    "email": email,
                    "type": "contact",
                    "phone": vals.get("phone"),
                })
                
                # Solo agregar documento si no existe duplicado
                if identification_document:
                    duplicate = self._find_partner_with_document(identification_document)
                    if duplicate:
                        _logger.warning(f"No se puede crear partner con documento {identification_document} porque ya existe en {duplicate.name}")
                        # Usar el partner existente
                        partner = duplicate
                        if not partner.active:
                            partner.active = True
                        # Actualizar con los nuevos datos
                        partner.write(partner_vals)
                    else:
                        partner_vals.update({
                            "identification_document": identification_document,
                            "vat": identification_document
                        })
                
                if not partner:
                    try:
                        partner = partner_obj.with_context(mail_create_nosubscribe=True).create(partner_vals)
                        _logger.info(f"Partner creado: {partner.name} (ID: {partner.id})")
                        
                        # Establecer document_type_id después de la creación
                        if nit_doc_type and partner.document_type_id != nit_doc_type:
                            try:
                                partner.with_context(skip_validation=True).write({'document_type_id': nit_doc_type})
                            except:
                                self._set_document_type_id_sql(partner.id, nit_doc_type)
                    except ValidationError as e:
                        if ('identification_document' in str(e) or 'vat' in str(e)) and identification_document:
                            # Reintentar sin documento
                            _logger.warning(f"Error de validación con documento, creando sin él: {str(e)}")
                            partner_vals.pop('identification_document', None)
                            partner_vals.pop('vat', None)
                            partner = partner_obj.with_context(mail_create_nosubscribe=True).create(partner_vals)
                            _logger.info(f"Partner creado sin documento: {partner.name}")
                            
                            # Registrar en log
                            message = f"Partner creado sin documento {identification_document} debido a duplicado"
                            common_log_line_obj.create_common_log_line_ept(
                                shopify_instance_id=instance.id,
                                module="shopify_ept",
                                message=message,
                                model_name='res.partner',
                                shopify_customer_data_queue_line_id=queue_line.id if queue_line else False
                            )
                        else:
                            raise
                
                # Crear vínculo con Shopify si no existe
                if partner and not existing_shopify:
                    self.create({
                        "shopify_customer_id": shopify_customer_id,
                        "shopify_instance_id": instance.id,
                        "partner_id": partner.id,
                    })
            
            # Actualizar CIUU si corresponde
            if partner and identification_document:
                try:
                    code = str(identification_document)
                    ciiu = self.env["ciiu.value"].search([("name", "=", code)], limit=1)
                    if not ciiu:
                        ciiu = self.env["ciiu.value"].create({"name": code, "code": code})
                    if ciiu.id not in partner.ciiu.ids:
                        partner.ciiu = [(4, ciiu.id)]
                except Exception as e:
                    _logger.error(f"Error al actualizar CIUU: {str(e)}")
            
            return partner
            
        except Exception as e:
            _logger.error(f"Error en shopify_create_contact_partner: {str(e)}", exc_info=True)
            common_log_line_obj.create_common_log_line_ept(
                shopify_instance_id=instance.id if instance else False,
                module="shopify_ept",
                message=f"Error al procesar cliente: {str(e)}",
                model_name='res.partner',
                shopify_customer_data_queue_line_id=queue_line.id if queue_line else False
            )
            return False
    
    @api.model
    def shopify_create_or_update_address(self, instance, shopify_customer_data, parent_partner, partner_type="contact"):
        """
        Create or update partner address from Shopify JSON.
        MODIFICADO: Mejorado para evitar duplicaciones en nombres de direcciones
        """
        partner_obj = self.env["res.partner"]
        partner_vals = self.shopify_prepare_partner_vals(shopify_customer_data)
        partner_vals["parent_id"] = parent_partner.id
        partner_vals["type"] = partner_type
        
        # NUEVO: Si el parent_partner tiene los campos de nombre completos,
        # usar esos datos para las direcciones también
        if (parent_partner.firstname and parent_partner.lastname and 
            not partner_vals.get("firstname") and not partner_vals.get("lastname")):
            
            partner_vals["firstname"] = parent_partner.firstname
            if parent_partner.othernames:
                partner_vals["othernames"] = parent_partner.othernames
            partner_vals["lastname"] = parent_partner.lastname
            if parent_partner.lastname2:
                partner_vals["lastname2"] = parent_partner.lastname2
            
            _logger.info(f"Usando nombres del parent para dirección: {parent_partner.firstname} {parent_partner.lastname}")
        
        # Documento de identificación para direcciones
        if shopify_customer_data.get("company"):
            company_value = str(shopify_customer_data.get("company")).strip()
            # Solo asignar si no hay conflicto
            duplicate = self._find_partner_with_document(company_value)
            if not duplicate or (duplicate.id == parent_partner.id):
                partner_vals["identification_document"] = company_value
                partner_vals["vat"] = company_value
            else:
                _logger.warning(f"No se asigna documento {company_value} a dirección porque ya existe en {duplicate.name}")
        
        # Buscar dirección existente
        address_partner = partner_obj._find_partner_ept(
            partner_vals,
            ["firstname", "lastname", "street", "street2", "city", "zip", "phone", "state_id", "country_id"],
            [("parent_id", "=", parent_partner.id), ("type", "=", partner_type)]
        )
        
        if not address_partner:
            try:
                address_partner = partner_obj.create(partner_vals)
                _logger.info(f"Dirección creada: {address_partner.name}")
            except ValidationError as e:
                if ('identification_document' in str(e) or 'vat' in str(e)) and 'identification_document' in partner_vals:
                    # Reintentar sin documento
                    partner_vals.pop('identification_document', None)
                    partner_vals.pop('vat', None)
                    address_partner = partner_obj.create(partner_vals)
                    _logger.info(f"Dirección creada sin documento debido a error: {str(e)}")
                else:
                    raise
        else:
            # Actualizar dirección existente solo si los nuevos datos son mejores
            update_vals = {}
            
            # Solo actualizar nombres si están vacíos en la dirección existente
            if partner_vals.get("firstname") and not address_partner.firstname:
                update_vals["firstname"] = partner_vals["firstname"]
            if partner_vals.get("othernames") and not address_partner.othernames:
                update_vals["othernames"] = partner_vals["othernames"]
            if partner_vals.get("lastname") and not address_partner.lastname:
                update_vals["lastname"] = partner_vals["lastname"]
            if partner_vals.get("lastname2") and not address_partner.lastname2:
                update_vals["lastname2"] = partner_vals["lastname2"]
            
            # Actualizar documento si no tiene uno
            if shopify_customer_data.get("company") and not address_partner.identification_document:
                company_value = str(shopify_customer_data.get("company")).strip()
                duplicate = self._find_partner_with_document(company_value)
                if not duplicate or duplicate.id == address_partner.id:
                    try:
                        update_vals.update({
                            "identification_document": company_value,
                            "vat": company_value
                        })
                    except ValidationError:
                        _logger.warning(f"No se pudo actualizar documento en dirección")
            
            if update_vals:
                address_partner.write(update_vals)
        
        # Actualizar CIUU
        if shopify_customer_data.get("company") and address_partner:
            try:
                code = str(shopify_customer_data.get("company"))
                ciiu = self.env["ciiu.value"].search([("name", "=", code)], limit=1)
                if not ciiu:
                    ciiu = self.env["ciiu.value"].create({"name": code, "code": code})
                if ciiu.id not in address_partner.ciiu.ids:
                    address_partner.ciiu = [(4, ciiu.id)]
            except Exception as e:
                _logger.error(f"Error al actualizar CIUU en dirección: {str(e)}")
        
        return address_partner

    def shopify_prepare_partner_vals(self, vals, instance=False):
        """
        Prepare base partner vals from Shopify JSON.
        MODIFICADO: Usa los 4 campos de Odoo correctamente para evitar duplicaciones
        """
        partner_obj = self.env["res.partner"]
        first_name = vals.get("first_name", "")
        last_name = vals.get("last_name", "")
        
        # MODIFICADO: No construir name directamente, usar los campos individuales
        # name = f"{first_name} {last_name}".strip()  # ELIMINAR ESTA LÍNEA
        
        zipcode = vals.get("zip")
        state_code = vals.get("province_code")
        country_code = vals.get("country_code")
        
        country = partner_obj.get_country(country_code) if country_code else False
        state = partner_obj.create_or_update_state_ept(country_code, state_code, zipcode, country) if country else False
        
        partner_vals = {
            "email": vals.get("email") or False,
            # "name": name,  # ELIMINAR ESTA LÍNEA - Dejar que Odoo compute el nombre
            "phone": vals.get("phone"),
            "street": vals.get("address1"),
            "street2": vals.get("address2"),
            "city": vals.get("city"),
            "zip": zipcode,
            "state_id": state and state.id or False,
            "country_id": country and country.id or False,
            "is_company": False,
            'lang': instance.shopify_lang_id.code if instance else None,
        }
        
        # NUEVO: Establecer los 4 campos de nombre correctamente
        first_name = (first_name or "").strip()
        last_name = (last_name or "").strip()
        
        if first_name:
            partner_vals["firstname"] = first_name
        if last_name:
            partner_vals["lastname"] = last_name
        
        # othernames y lastname2 se dejan vacíos para las direcciones
        # ya que Shopify solo envía first_name y last_name para las direcciones
        
        # Establecer valores por defecto para los tipos de identificación
        nit_id_type = self._get_nit_identification_type_id()
        nit_doc_type = self._get_nit_document_type_id()
        no_responsable_iva_id = self._get_no_responsable_iva_fiscal_position_id()
        
        if nit_id_type:
            partner_vals['l10n_latam_identification_type_id'] = nit_id_type
        if nit_doc_type:
            partner_vals['document_type_id'] = nit_doc_type
        if no_responsable_iva_id:
            partner_vals['property_account_position_id'] = no_responsable_iva_id
        
        # No asignar documento aquí, se hace en los métodos que llaman
        # para poder validar duplicados primero
        
        return partner_obj.remove_special_chars_from_partner_vals(partner_vals)

    def search_shopify_partner(self, shopify_customer_id, shopify_instance_id):
        """
        Search the res.partner via EPT link.
        """
        shopify_partner = self.search([
            ("shopify_customer_id", "=", shopify_customer_id),
            ("shopify_instance_id", "=", shopify_instance_id)
        ], limit=1)
        return shopify_partner.partner_id if shopify_partner else False

    def create_customer_as_company(self, vals, partner):
        """
        Create a company partner for a customer record.
        """
        partner_obj = self.env["res.partner"]
        company_name = vals.get('company')
        if not company_name:
            return False
            
        company = partner_obj.search([
            ('name', '=', company_name), 
            ('is_company', '=', True)
        ], limit=1)
        
        if not company:
            parent_id = partner.parent_id.id if partner and partner.parent_id else (partner.id if partner else False)
            # Obtener los IDs correctos para NIT
            nit_id_type = self._get_nit_identification_type_id()
            nit_doc_type = self._get_nit_document_type_id()
            no_responsable_iva_id = self._get_no_responsable_iva_fiscal_position_id()
            
            company_vals = {
                'name': company_name,
                'is_company': True,
                'customer_rank': 1,
                'parent_id': parent_id,
            }
            
            # Solo establecer los tipos de identificación si se encontraron
            if nit_id_type:
                company_vals['l10n_latam_identification_type_id'] = nit_id_type
            if nit_doc_type:
                company_vals['document_type_id'] = nit_doc_type
            if no_responsable_iva_id:
                company_vals['property_account_position_id'] = no_responsable_iva_id
            
            # Verificar si puede tener el documento
            duplicate = self._find_partner_with_document(company_name)
            if not duplicate:
                company_vals['identification_document'] = company_name
                company_vals['vat'] = company_name
            else:
                _logger.warning(f"No se asigna documento {company_name} a empresa porque ya existe en {duplicate.name}")
            
            try:
                company = partner_obj.create(company_vals)
                # Establecer document_type_id después de la creación si es necesario
                if nit_doc_type and company.document_type_id != nit_doc_type:
                    try:
                        company.with_context(skip_validation=True).write({'document_type_id': nit_doc_type})
                    except:
                        self._set_document_type_id_sql(company.id, nit_doc_type)
            except ValidationError as e:
                if 'identification_document' in str(e) or 'vat' in str(e):
                    company_vals.pop('identification_document', None)
                    company_vals.pop('vat', None)
                    company = partner_obj.create(company_vals)
                    _logger.info(f"Empresa creada sin documento: {company.name}")
                else:
                    raise
                    
        return company

    def update_partner_with_company(self, instance, address_details, parent, partner):
        """
        Assign company relationship based on import_customer_as_company flag.
        """
        if address_details.get('company') and instance.import_customer_as_company:
            company = self.create_customer_as_company(address_details, parent)
            if company:
                if parent:
                    if company.parent_id != partner:
                        partner.parent_id = company
                else:
                    if not partner.parent_id:
                        partner.parent_id = company
                
                # Actualizar documento del partner si es posible
                if partner and address_details.get('company'):
                    company_value = str(address_details.get('company')).strip()
                    if not partner.identification_document and not partner.vat:
                        duplicate = self._find_partner_with_document(company_value)
                        if not duplicate or duplicate.id == partner.id:
                            try:
                                partner.write({
                                    "identification_document": company_value,
                                    "vat": company_value
                                })
                            except ValidationError:
                                _logger.warning(f"No se pudo actualizar documento en partner")
        
        return partner

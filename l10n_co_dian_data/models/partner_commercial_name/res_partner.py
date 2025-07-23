# -*- coding: utf-8 -*-
# Copyright 2019 Joan Marín <Github@Diegoivanc>
# Copyright 2019 Joan Marín <Github@JoanMarin>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import models, fields, api, _


class ResPartner(models.Model):
    _inherit = 'res.partner'

    commercial_name = fields.Char(string='Commercial Name')

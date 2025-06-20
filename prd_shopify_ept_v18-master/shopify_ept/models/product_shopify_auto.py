# -*- coding: utf-8 -*-
from odoo import api, models

_PLACEHOLDER_CAT = "Shopify‑Placeholder"


class ProductProduct(models.Model):
    _inherit = "product.product"

    # ---------------------------------------------------------
    # Helpers
    # ---------------------------------------------------------
    @api.model
    def _get_placeholder_category(self):
        cat = self.env["product.category"].search(
            [("name", "=", _PLACEHOLDER_CAT)], limit=1
        )
        return cat or self.env["product.category"].create({"name": _PLACEHOLDER_CAT})

    # ---------------------------------------------------------
    # Public API
    # ---------------------------------------------------------
    @api.model
    def shopify_find_or_create(self, line_json):
        """Ensure a product exists for the given Shopify line item."""
        sku = line_json.get("sku") or line_json.get("variant_id") or line_json.get("id")
        if not sku:
            return self

        product = self.search([("default_code", "=", sku)], limit=1)
        if product:
            return product

        vals = {
            "name": line_json.get("title") or sku,
            "default_code": sku,
            "type": "product",
            "sale_ok": True,
            "purchase_ok": False,
            "categ_id": self._get_placeholder_category().id,
            "list_price": line_json.get("price") or 0.0,
        }
        return self.create(vals)

# -*- coding: utf-8 -*-
"""
Sync tags from Shopify and ensure unique SKUs - WITHOUT descriptions.

– Removes/ignores body_html completely (no descriptions)
– Ensures every variant has a UNIQUE SKU (fallback AUTO-<variant_id>)
– Copies Shopify tags to product_tag_ids
– Works in CREATE and UPDATE flows
"""

import json
import uuid
import logging
from odoo import models, api, _

_logger = logging.getLogger(__name__)


# ----------------------------- helpers -------------------------------- #

def _apply_tags(ept_rec, tag_string):
    """Create / attach product.tag records to the real template."""
    if not ept_rec or not tag_string or not isinstance(tag_string, str):
        return

    names = {n.strip() for n in tag_string.split(",") if n.strip()}
    if not names:
        return

    Tag = ept_rec.env["product.tag"]
    tmpl = ept_rec.product_tmpl_id

    tags = Tag.search([("name", "in", list(names))])
    existing = set(tags.mapped("name"))
    for name in names - existing:
        tags |= Tag.create({"name": name})

    tmpl.write({"product_tag_ids": [(4, t.id) for t in tags]})


# ----------------------------- patch ---------------------------------- #

class ShopifyProductTemplate(models.Model):
    _inherit = "shopify.product.template.ept"

    # ---------- internal utilities ---------- #
    def _ensure_unique_sku(self, sku):
        """
        Make SKU unique in Odoo (product.product.default_code).
        If 'SKU', tries SKU, SKU-1, SKU-2, ...
        """
        Product = self.env["product.product"]
        base = sku or "AUTO"
        candidate = base
        counter = 1
        while Product.search_count([("default_code", "=", candidate)]):
            candidate = f"{base}-{counter}"
            counter += 1
        return candidate

    def _prep_vals(self, template_data):
        """Remove descriptions completely and ensure UNIQUE SKU."""
        if not isinstance(template_data, dict):
            return

        # 1) Remove descriptions completely
        template_data.pop("body_html", None)
        template_data.pop("description_sale", None)
        template_data.pop("description", None)

        # 2) Ensure every variant has a UNIQUE SKU
        variants = template_data.get("variants") or []
        for v in variants:
            if not isinstance(v, dict):
                continue

            sku = (v.get("sku") or "").strip()
            if not sku:
                vid = v.get("id") or uuid.uuid4().hex[:8]
                sku = f"AUTO-{vid}"

            # guarantee uniqueness against Odoo DB
            v["sku"] = self._ensure_unique_sku(sku)

    # ---------- CREATE flow ---------- #
    @api.model
    def sync_new_product(
        self,
        template_data,
        instance,
        product_category,
        model_name="import_template",
        log_book=False,
        add_product_in_queue=True,
        queue_line=False,
    ):
        self._prep_vals(template_data)

        ept_rec = super().sync_new_product(
            template_data,
            instance,
            product_category,
            model_name,
            log_book,
            add_product_in_queue,
        )

        if ept_rec:
            _apply_tags(ept_rec, template_data.get("tags") or "")
        return ept_rec

    # ---------- UPDATE flow ---------- #
    def shopify_sync_products(
        self,
        product_queue_line,
        instance,
        model_name="import_template",
        *args,
    ):
        raw = "{}"
        for field in ("exported_record", "exported_data", "exported_json", "product_data"):
            if hasattr(product_queue_line, field):
                val = getattr(product_queue_line, field)
                if isinstance(val, str) and val.strip():
                    raw = val
                    break

        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
        if not isinstance(data, dict):
            data = {}

        self._prep_vals(data)

        ept_rec = super().shopify_sync_products(
            product_queue_line,
            instance,
            model_name,
            *args
        )

        if ept_rec:
            prod = ept_rec.product_tmpl_id
            
            # Clear any existing descriptions
            prod.write({
                "description_sale": "",
                **({"description": ""} if hasattr(prod, "description") else {})
            })

            _apply_tags(ept_rec, data.get("tags") or "")

        return ept_rec
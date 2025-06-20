# -*- coding: utf-8 -*-
from odoo import api, models


class ShopifyOrderDataQueueLine(models.Model):
    _inherit = "shopify.order.data.queue.line.ept"

    @api.model
    def process_order_data_queue_line(self, *args, **kwargs):
        """Create partner & products before running the original logic."""
        order_json = kwargs.get("order_json") or {}
        customer_json = order_json.get("customer", {})

        # -- ensure partner exists --
        if customer_json:
            partner = self.env["res.partner"].shopify_find_or_create(customer_json)
            if partner:
                kwargs.setdefault("partner_id", partner.id)

        # -- ensure products exist --
        for line in order_json.get("line_items", []):
            self.env["product.product"].shopify_find_or_create(line)

        # call original method
        return super().process_order_data_queue_line(*args, **kwargs)

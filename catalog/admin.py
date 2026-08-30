from django.contrib import admin

from .models import Product, Seller


@admin.register(Seller)
class SellerAdmin(admin.ModelAdmin):
    list_display = ("seller_id", "city", "state")
    list_filter = ("state",)
    search_fields = ("seller_id", "city")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("product_id", "category", "category_en", "weight_g", "photos_qty")
    list_filter = ("category_en",)
    search_fields = ("product_id", "category", "category_en")

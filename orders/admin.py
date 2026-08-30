from django.contrib import admin

from .models import Customer, Order, OrderItem, Payment, Review


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("customer_id", "customer_unique_id", "city", "state")
    list_filter = ("state",)
    search_fields = ("customer_id", "customer_unique_id", "city")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "order_id", "status", "purchased_at", "delivered_at", "estimated_delivery_at",
    )
    list_filter = ("status",)
    search_fields = (
        "order_id", "customer__customer_id", "customer__customer_unique_id",
    )
    raw_id_fields = ("customer",)
    date_hierarchy = "purchased_at"


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ("order", "item_seq", "product", "seller", "price", "freight_value")
    list_filter = ("seller__state",)
    search_fields = (
        "order__order_id", "product__product_id", "seller__seller_id",
    )
    raw_id_fields = ("order", "product", "seller")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("order", "seq", "payment_type", "installments", "value")
    list_filter = ("payment_type",)
    search_fields = ("order__order_id",)
    raw_id_fields = ("order",)


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("review_id", "order", "score", "created_at", "answered_at")
    list_filter = ("score",)
    search_fields = ("review_id", "order__order_id")
    raw_id_fields = ("order",)

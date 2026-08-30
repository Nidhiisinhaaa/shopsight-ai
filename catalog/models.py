from django.db import models


class Seller(models.Model):
    seller_id = models.CharField(max_length=32, primary_key=True)
    zip_prefix = models.CharField(max_length=10, blank=True)
    city = models.CharField(max_length=128, blank=True)
    state = models.CharField(max_length=2, blank=True, db_index=True)

    class Meta:
        ordering = ["seller_id"]

    def __str__(self):
        return self.seller_id


class Product(models.Model):
    product_id = models.CharField(max_length=32, primary_key=True)
    category = models.CharField(max_length=64, blank=True)
    category_en = models.CharField(max_length=64, blank=True)
    name_length = models.PositiveIntegerField(null=True, blank=True)
    description_length = models.PositiveIntegerField(null=True, blank=True)
    photos_qty = models.PositiveIntegerField(null=True, blank=True)
    weight_g = models.PositiveIntegerField(null=True, blank=True)
    length_cm = models.PositiveIntegerField(null=True, blank=True)
    height_cm = models.PositiveIntegerField(null=True, blank=True)
    width_cm = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["product_id"]

    def __str__(self):
        return self.product_id

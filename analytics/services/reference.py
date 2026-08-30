"""Reference data for the dashboard filter bar (not analytics)."""

from django.core.cache import cache

from catalog.models import Product
from orders.models import Customer

BR_STATES = [
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS",
    "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC",
    "SP", "SE", "TO",
]


def filter_options():
    """States and categories present in the data, for the filter dropdowns."""
    key = "svc:filter_options"
    hit = cache.get(key)
    if hit is not None:
        return hit
    categories = sorted(
        c
        for c in Product.objects.values_list("category_en", flat=True).distinct()
        if c
    )
    states = sorted(
        s
        for s in Customer.objects.values_list("state", flat=True).distinct()
        if s
    ) or BR_STATES
    out = {"states": states, "categories": categories}
    cache.set(key, out, 300)
    return out

import random
from datetime import datetime, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone
from faker import Faker

from catalog.models import Product, Seller
from orders.models import Customer, Order, OrderItem, Payment, Review

from ._util import Progress, hexid

# (portuguese, english) — english drives the dashboard's category grouping.
CATEGORIES = [
    ("cama_mesa_banho", "bed_bath_table"),
    ("beleza_saude", "health_beauty"),
    ("esporte_lazer", "sports_leisure"),
    ("informatica_acessorios", "computers_accessories"),
    ("moveis_decoracao", "furniture_decor"),
    ("utilidades_domesticas", "housewares"),
    ("relogios_presentes", "watches_gifts"),
    ("telefonia", "telephony"),
    ("automotivo", "auto"),
    ("brinquedos", "toys"),
    ("cool_stuff", "cool_stuff"),
    ("ferramentas_jardim", "garden_tools"),
    ("perfumaria", "perfumery"),
    ("bebes", "baby"),
    ("eletronicos", "electronics"),
    ("papelaria", "stationery"),
    ("fashion_bolsas_e_acessorios", "fashion_bags_accessories"),
    ("pet_shop", "pet_shop"),
    ("moveis_escritorio", "office_furniture"),
    ("consoles_games", "consoles_games"),
]

# Relative order volume by state (SP-dominated, like the real marketplace).
STATE_WEIGHTS = {
    "SP": 42, "RJ": 13, "MG": 12, "RS": 5.5, "PR": 5, "SC": 3.6, "BA": 3.4,
    "DF": 2.1, "GO": 2.0, "ES": 2.0, "PE": 1.8, "CE": 1.4, "PA": 1.0,
    "MT": 0.9, "MA": 0.8, "MS": 0.7, "PB": 0.6, "RN": 0.5, "AL": 0.4,
    "PI": 0.4, "SE": 0.3, "RO": 0.3, "TO": 0.2, "AM": 0.15, "AC": 0.1,
    "AP": 0.08, "RR": 0.05,
}
# Remote states get a longer delivery tail so the state heatmap varies.
REMOTE = {"AM", "RR", "AP", "AC", "RO", "PA", "TO", "MA", "PI", "MT"}

PAYMENT_TYPES = [("credit_card", 74), ("boleto", 19), ("voucher", 5), ("debit_card", 2)]
IN_TRANSIT = ["shipped", "invoiced", "processing", "approved"]

WINDOW_DAYS = 548  # ~18 months
FLUSH_ORDER = (Review, Payment, OrderItem, Order, Customer, Product, Seller)


def _category_weights(n):
    # Power law tuned so the top 5 categories are ~55% of volume.
    raw = [1.0 / (i + 1) ** 0.8 for i in range(n)]
    total = sum(raw)
    return [x / total for x in raw]


def _review_weights(delay_days):
    """Score weights [1..5] as a function of delivery delay (negative = early).

    Encodes a genuine negative relationship: the later an order, the lower
    the score. The dashboard's headline insight depends on this.
    """
    if delay_days <= -5:
        return [1, 2, 4, 25, 68]
    if delay_days <= 0:
        return [2, 4, 9, 32, 53]
    if delay_days <= 3:
        return [12, 18, 30, 26, 14]
    if delay_days <= 7:
        return [32, 30, 22, 11, 5]
    return [56, 26, 11, 5, 2]


class Command(BaseCommand):
    help = (
        "Generate deterministic synthetic data with the Olist schema so the "
        "product ships with zero licensed data. Flushes existing rows first "
        "unless --append is given."
    )

    def add_arguments(self, parser):
        parser.add_argument("--orders", type=int, default=25000)
        parser.add_argument(
            "--seed", type=int, default=42, help="RNG seed for reproducible output."
        )
        parser.add_argument(
            "--append",
            action="store_true",
            help="Keep existing rows instead of flushing first.",
        )

    def handle(self, *args, **options):
        n_orders = max(1, options["orders"])
        seed = options["seed"]
        rng = random.Random(seed)
        Faker.seed(seed)
        fake = Faker("pt_BR")

        if not options["append"]:
            self.stdout.write("Flushing tables...")
            for model in FLUSH_ORDER:
                model.objects.all().delete()

        cats = list(range(len(CATEGORIES)))
        cat_w = _category_weights(len(CATEGORIES))
        states = list(STATE_WEIGHTS)
        state_w = list(STATE_WEIGHTS.values())
        cities = [fake.city() for _ in range(250)]
        messages = [
            fake.sentence(nb_words=rng.randint(4, 14)) for _ in range(300)
        ]

        # -- sellers ---------------------------------------------------------
        n_sellers = min(1200, max(60, n_orders // 40))
        sellers = [
            Seller(
                seller_id=hexid(rng),
                zip_prefix=f"{rng.randint(1000, 99999):05d}",
                city=rng.choice(cities),
                state=rng.choices(states, state_w)[0],
            )
            for _ in range(n_sellers)
        ]
        Seller.objects.bulk_create(sellers, batch_size=2000)
        self.stdout.write(f"  sellers: {len(sellers):,}")

        # -- products ------------------------------------------------------
        n_products = min(8000, max(150, n_orders // 6))
        products, by_cat = [], {c: [] for c in cats}
        for _ in range(n_products):
            ci = rng.choices(cats, cat_w)[0]
            pt, en = CATEGORIES[ci]
            product = Product(
                product_id=hexid(rng),
                category=pt,
                category_en=en,
                name_length=rng.randint(20, 60),
                description_length=rng.randint(60, 3200),
                photos_qty=rng.randint(1, 6),
                weight_g=int(rng.lognormvariate(6.6, 1.0)),
                length_cm=rng.randint(8, 105),
                height_cm=rng.randint(2, 65),
                width_cm=rng.randint(8, 85),
            )
            products.append(product)
            by_cat[ci].append(product)
        Product.objects.bulk_create(products, batch_size=2000)
        nonempty_cats = [c for c in cats if by_cat[c]]
        self.stdout.write(f"  products: {len(products):,}")

        # -- purchase-day distribution: weekend dip + November spike -----
        end = timezone.localdate()
        start = end - timedelta(days=WINDOW_DAYS)
        span = (end - start).days
        days = [start + timedelta(days=i) for i in range(span + 1)]

        def day_weight(d):
            w = 1.0
            if d.weekday() >= 5:
                w *= 0.62
            if d.month == 11:
                w *= 1.9
            elif d.month == 12 and d.day <= 20:
                w *= 1.25
            w *= 1.0 + 0.35 * ((d - start).days / span)  # mild growth
            return w

        order_days = rng.choices(days, [day_weight(d) for d in days], k=n_orders)

        # -- people pool (customer_unique_id shared by repeat buyers) ----
        n_people = max(1, int(n_orders * 0.75))
        people = [
            (hexid(rng), rng.choices(states, state_w)[0], rng.choice(cities))
            for _ in range(n_people)
        ]

        # -- orders + children ------------------------------------------
        customers, orders, items, payments, reviews = [], [], [], [], []
        prog = Progress(self, "orders")
        for i in range(n_orders):
            day = order_days[i]
            purchased = timezone.make_aware(
                datetime(
                    day.year, day.month, day.day,
                    rng.randint(0, 23), rng.randint(0, 59), rng.randint(0, 59),
                )
            )
            uid, cust_state, cust_city = people[rng.randrange(n_people)]
            cust_id = hexid(rng)
            customers.append(
                Customer(
                    customer_id=cust_id,
                    customer_unique_id=uid,
                    zip_prefix=f"{rng.randint(1000, 99999):05d}",
                    city=cust_city,
                    state=cust_state,
                )
            )

            roll = rng.random()
            if roll < 0.07:
                status = "canceled"
            elif roll < 0.09:
                status = "unavailable"
            elif roll < 0.11:
                status = rng.choice(IN_TRANSIT)
            else:
                status = "delivered"

            seller = sellers[rng.randrange(len(sellers))]
            approved = purchased + timedelta(hours=rng.uniform(0.1, 28))
            carrier_at = delivered_at = estimated_at = None
            delay_days = None

            if status == "delivered" or status in IN_TRANSIT:
                promise = rng.lognormvariate(2.45, 0.35)
                if cust_state in REMOTE:
                    promise *= 1.5
                estimated_at = purchased + timedelta(days=promise)
            if status == "delivered":
                mu, sigma = 2.0, 0.45
                if cust_state in REMOTE:
                    mu, sigma = mu + 0.5, sigma + 0.22
                if seller.state in REMOTE:
                    mu, sigma = mu + 0.2, sigma + 0.1
                actual = min(rng.lognormvariate(mu, sigma), 120.0)
                carrier_at = purchased + timedelta(
                    days=actual * rng.uniform(0.15, 0.45)
                )
                delivered_at = purchased + timedelta(days=actual)
                delay_days = (delivered_at - estimated_at).total_seconds() / 86400
            elif status in IN_TRANSIT:
                carrier_at = approved + timedelta(days=rng.uniform(0.5, 4))

            order_id = hexid(rng)
            orders.append(
                Order(
                    order_id=order_id,
                    customer_id=cust_id,
                    status=status,
                    purchased_at=purchased,
                    approved_at=approved,
                    carrier_handed_at=carrier_at,
                    delivered_at=delivered_at,
                    estimated_delivery_at=estimated_at,
                )
            )

            # items — one product/seller per order, 1-4 units (Olist's common case)
            ci = rng.choices(cats, cat_w)[0]
            if not by_cat[ci]:
                ci = rng.choice(nonempty_cats)
            bucket = by_cat[ci]
            product = bucket[rng.randrange(len(bucket))]
            units = rng.choices([1, 2, 3, 4], weights=[80, 13, 5, 2])[0]
            price = Decimal(str(round(rng.lognormvariate(4.0, 0.8), 2)))
            wkg = (product.weight_g or 500) / 1000
            freight = 6 + wkg * 2.5 + (8 if cust_state in REMOTE else 0) + rng.uniform(-2, 6)
            freight = Decimal(str(round(max(freight, 0.0), 2)))
            limit = purchased + timedelta(days=rng.uniform(1, 6))
            for seq in range(1, units + 1):
                items.append(
                    OrderItem(
                        order_id=order_id,
                        item_seq=seq,
                        product_id=product.product_id,
                        seller_id=seller.seller_id,
                        shipping_limit_at=limit,
                        price=price,
                        freight_value=freight,
                    )
                )
            order_total = (price + freight) * units

            # payment
            ptype = rng.choices(
                [t for t, _ in PAYMENT_TYPES], weights=[w for _, w in PAYMENT_TYPES]
            )[0]
            installments = (
                rng.choices(
                    [1, 2, 3, 4, 5, 6, 8, 10], weights=[42, 18, 13, 8, 6, 6, 4, 3]
                )[0]
                if ptype == "credit_card"
                else 1
            )
            payments.append(
                Payment(
                    order_id=order_id,
                    seq=1,
                    payment_type=ptype,
                    installments=installments,
                    value=order_total,
                )
            )

            # review — only delivered orders, ~90% coverage
            if status == "delivered" and rng.random() < 0.90:
                score = rng.choices(
                    [1, 2, 3, 4, 5], weights=_review_weights(delay_days)
                )[0]
                created = delivered_at + timedelta(days=rng.uniform(0.5, 12))
                answered = (
                    created + timedelta(days=rng.uniform(0.2, 6))
                    if rng.random() < 0.7
                    else None
                )
                reviews.append(
                    Review(
                        review_id=hexid(rng),
                        order_id=order_id,
                        score=score,
                        title="",
                        message=rng.choice(messages) if rng.random() < 0.4 else "",
                        created_at=created,
                        answered_at=answered,
                    )
                )
            prog.tick()
        prog.done()

        Customer.objects.bulk_create(customers, batch_size=2000)
        self.stdout.write(f"  customers: {len(customers):,}")
        Order.objects.bulk_create(orders, batch_size=2000)
        self.stdout.write(f"  orders: {len(orders):,}")
        OrderItem.objects.bulk_create(items, batch_size=2000)
        self.stdout.write(f"  order_items: {len(items):,}")
        Payment.objects.bulk_create(payments, batch_size=2000)
        self.stdout.write(f"  payments: {len(payments):,}")
        Review.objects.bulk_create(reviews, batch_size=2000)
        self.stdout.write(f"  reviews: {len(reviews):,}")

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(orders):,} orders (seed={seed}) from {start} to {end}."
            )
        )

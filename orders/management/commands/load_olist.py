import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog.models import Product, Seller
from orders.models import Customer, Order, OrderItem, Payment, Review

from ._util import Progress, Summary, parse_ts

FILES = {
    "sellers": "olist_sellers_dataset.csv",
    "products": "olist_products_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
    "customers": "olist_customers_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
}

# Reverse dependency order for --flush.
FLUSH_ORDER = (Review, Payment, OrderItem, Order, Customer, Product, Seller)


def _int(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _dec(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0.00")


class Command(BaseCommand):
    help = (
        "Load the Olist Brazilian E-Commerce CSVs from a directory. "
        "Rows with a missing FK target are skipped and counted; re-running is "
        "idempotent (ignore_conflicts). --flush clears the tables first."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--path", required=True, help="Directory holding the Olist CSVs."
        )
        parser.add_argument(
            "--flush",
            action="store_true",
            help="Delete every row in the target tables before loading.",
        )

    def handle(self, *args, **options):
        base = Path(options["path"])
        if not base.is_dir():
            raise CommandError(f"--path is not a directory: {base}")
        missing = [name for name in FILES.values() if not (base / name).exists()]
        if missing:
            raise CommandError("Missing CSV(s) in --path: " + ", ".join(missing))

        if options["flush"]:
            self.stdout.write("Flushing tables...")
            for model in FLUSH_ORDER:
                model.objects.all().delete()

        summary = Summary()
        translations = self._translations(
            base / FILES["category_translation"], summary
        )
        self._sellers(base / FILES["sellers"], summary)
        self._products(base / FILES["products"], translations, summary)
        self._customers(base / FILES["customers"], summary)
        self._orders(base / FILES["orders"], summary)
        self._items(base / FILES["order_items"], summary)
        self._payments(base / FILES["payments"], summary)
        self._reviews(base / FILES["reviews"], summary)
        summary.add("geolocation", "-", "-", "-", "not modeled; skipped")

        self.stdout.write("\n" + summary.render() + "\n")

    # ------------------------------------------------------------------ utils

    @staticmethod
    def _read(path):
        # utf-8-sig transparently strips a BOM (the translation CSV has one).
        with open(path, newline="", encoding="utf-8-sig") as fh:
            yield from csv.DictReader(fh)

    def _bulk(self, model, objs):
        before = model.objects.count()
        with transaction.atomic():
            model.objects.bulk_create(
                objs, batch_size=2000, ignore_conflicts=True
            )
        return model.objects.count() - before

    def _finish(self, summary, name, read, built, loaded, fk_skipped=0, dup_skipped=0):
        conflict = built - loaded
        parts = []
        if fk_skipped:
            parts.append(f"missing FK: {fk_skipped}")
        if dup_skipped:
            parts.append(f"duplicate id: {dup_skipped}")
        if conflict > 0:
            parts.append(f"already present: {conflict}")
        summary.add(name, read, loaded, read - loaded, "; ".join(parts) or "-")

    # ------------------------------------------------------------- per file

    def _translations(self, path, summary):
        mapping, read = {}, 0
        for row in self._read(path):
            read += 1
            mapping[row["product_category_name"]] = row[
                "product_category_name_english"
            ]
        summary.add("category_translation", read, read, 0, "lookup only")
        return mapping

    def _sellers(self, path, summary):
        objs, seen, read = [], set(), 0
        for row in self._read(path):
            read += 1
            pk = row["seller_id"]
            if pk in seen:
                continue
            seen.add(pk)
            objs.append(
                Seller(
                    seller_id=pk,
                    zip_prefix=(row.get("seller_zip_code_prefix") or "").strip(),
                    city=(row.get("seller_city") or "").strip(),
                    state=(row.get("seller_state") or "").strip(),
                )
            )
        loaded = self._bulk(Seller, objs)
        self._finish(
            summary, "sellers", read, len(objs), loaded, dup_skipped=read - len(objs)
        )

    def _products(self, path, translations, summary):
        objs, seen, read = [], set(), 0
        for row in self._read(path):
            read += 1
            pk = row["product_id"]
            if pk in seen:
                continue
            seen.add(pk)
            cat = (row.get("product_category_name") or "").strip()
            objs.append(
                Product(
                    product_id=pk,
                    category=cat,
                    category_en=translations.get(cat, cat),
                    name_length=_int(row.get("product_name_lenght")),
                    description_length=_int(row.get("product_description_lenght")),
                    photos_qty=_int(row.get("product_photos_qty")),
                    weight_g=_int(row.get("product_weight_g")),
                    length_cm=_int(row.get("product_length_cm")),
                    height_cm=_int(row.get("product_height_cm")),
                    width_cm=_int(row.get("product_width_cm")),
                )
            )
        loaded = self._bulk(Product, objs)
        self._finish(
            summary, "products", read, len(objs), loaded, dup_skipped=read - len(objs)
        )

    def _customers(self, path, summary):
        objs, seen, read = [], set(), 0
        for row in self._read(path):
            read += 1
            pk = row["customer_id"]
            if pk in seen:
                continue
            seen.add(pk)
            objs.append(
                Customer(
                    customer_id=pk,
                    customer_unique_id=(row.get("customer_unique_id") or "").strip(),
                    zip_prefix=(row.get("customer_zip_code_prefix") or "").strip(),
                    city=(row.get("customer_city") or "").strip(),
                    state=(row.get("customer_state") or "").strip(),
                )
            )
        loaded = self._bulk(Customer, objs)
        self._finish(
            summary, "customers", read, len(objs), loaded, dup_skipped=read - len(objs)
        )

    def _orders(self, path, summary):
        customer_ids = set(Customer.objects.values_list("pk", flat=True))
        valid = set(Order.Status.values)
        objs, seen, read, fk_skip, dup = [], set(), 0, 0, 0
        prog = Progress(self, "orders")
        for row in self._read(path):
            read += 1
            pk = row["order_id"]
            if pk in seen:
                dup += 1
                continue
            cust = row["customer_id"]
            if cust not in customer_ids:
                fk_skip += 1
                continue
            purchased = parse_ts(row.get("order_purchase_timestamp"))
            if purchased is None:
                fk_skip += 1  # purchased_at is NOT NULL — row is unusable
                continue
            seen.add(pk)
            status = (row.get("order_status") or "").strip()
            objs.append(
                Order(
                    order_id=pk,
                    customer_id=cust,
                    status=status if status in valid else Order.Status.CREATED,
                    purchased_at=purchased,
                    approved_at=parse_ts(row.get("order_approved_at")),
                    carrier_handed_at=parse_ts(
                        row.get("order_delivered_carrier_date")
                    ),
                    delivered_at=parse_ts(
                        row.get("order_delivered_customer_date")
                    ),
                    estimated_delivery_at=parse_ts(
                        row.get("order_estimated_delivery_date")
                    ),
                )
            )
            prog.tick()
        prog.done()
        anomalies = sum(
            1
            for o in objs
            if o.delivered_at
            and o.carrier_handed_at
            and o.delivered_at < o.carrier_handed_at
        )
        loaded = self._bulk(Order, objs)
        self._finish(
            summary, "orders", read, len(objs), loaded,
            fk_skipped=fk_skip, dup_skipped=dup,
        )
        if anomalies:
            self.stdout.write(
                self.style.WARNING(
                    f"  note: {anomalies} order(s) have delivered_at earlier than "
                    f"carrier_handed_at (kept as-is)"
                )
            )

    def _items(self, path, summary):
        order_ids = set(Order.objects.values_list("pk", flat=True))
        product_ids = set(Product.objects.values_list("pk", flat=True))
        seller_ids = set(Seller.objects.values_list("pk", flat=True))
        objs, seen, read, fk_skip, dup = [], set(), 0, 0, 0
        prog = Progress(self, "order_items")
        for row in self._read(path):
            read += 1
            oid, pid, sid = row["order_id"], row["product_id"], row["seller_id"]
            if (
                oid not in order_ids
                or pid not in product_ids
                or sid not in seller_ids
            ):
                fk_skip += 1
                continue
            seq = _int(row.get("order_item_id")) or 1
            key = (oid, seq)
            if key in seen:
                dup += 1
                continue
            seen.add(key)
            objs.append(
                OrderItem(
                    order_id=oid,
                    item_seq=seq,
                    product_id=pid,
                    seller_id=sid,
                    shipping_limit_at=parse_ts(row.get("shipping_limit_date")),
                    price=_dec(row.get("price")),
                    freight_value=_dec(row.get("freight_value")),
                )
            )
            prog.tick()
        prog.done()
        loaded = self._bulk(OrderItem, objs)
        self._finish(
            summary, "order_items", read, len(objs), loaded,
            fk_skipped=fk_skip, dup_skipped=dup,
        )

    def _payments(self, path, summary):
        order_ids = set(Order.objects.values_list("pk", flat=True))
        objs, seen, read, fk_skip, dup = [], set(), 0, 0, 0
        prog = Progress(self, "payments")
        for row in self._read(path):
            read += 1
            oid = row["order_id"]
            if oid not in order_ids:
                fk_skip += 1
                continue
            seq = _int(row.get("payment_sequential")) or 1
            key = (oid, seq)
            if key in seen:
                dup += 1
                continue
            seen.add(key)
            objs.append(
                Payment(
                    order_id=oid,
                    seq=seq,
                    payment_type=(row.get("payment_type") or "").strip(),
                    installments=_int(row.get("payment_installments")) or 1,
                    value=_dec(row.get("payment_value")),
                )
            )
            prog.tick()
        prog.done()
        loaded = self._bulk(Payment, objs)
        self._finish(
            summary, "payments", read, len(objs), loaded,
            fk_skipped=fk_skip, dup_skipped=dup,
        )

    def _reviews(self, path, summary):
        order_ids = set(Order.objects.values_list("pk", flat=True))
        objs, seen, read, fk_skip, dup = [], set(), 0, 0, 0
        prog = Progress(self, "reviews")
        for row in self._read(path):
            read += 1
            rid, oid = row["review_id"], row["order_id"]
            if oid not in order_ids:
                fk_skip += 1
                continue
            if rid in seen:
                dup += 1
                continue
            seen.add(rid)
            score = _int(row.get("review_score")) or 0
            score = min(5, max(1, score))
            objs.append(
                Review(
                    review_id=rid,
                    order_id=oid,
                    score=score,
                    title=(row.get("review_comment_title") or "").strip()[:255],
                    message=(row.get("review_comment_message") or "").strip(),
                    created_at=parse_ts(row.get("review_creation_date")),
                    answered_at=parse_ts(row.get("review_answer_timestamp")),
                )
            )
            prog.tick()
        prog.done()
        loaded = self._bulk(Review, objs)
        self._finish(
            summary, "reviews", read, len(objs), loaded,
            fk_skipped=fk_skip, dup_skipped=dup,
        )

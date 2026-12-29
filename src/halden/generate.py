"""Generate 12 months of fictional source data for Halden & Co., an online home-goods retailer.

Writes CSV files to data/landing/ — the stand-in for an S3 landing zone. The data is deterministic
(fixed seed) and deliberately includes the mess real sources have: re-delivered duplicate orders,
inconsistent channel labels and stray whitespace. Customers are identified only by a SHA-256 hash —
no personal data is ever generated.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import math
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

START = date(2025, 12, 1)
END = date(2026, 11, 30)
CHANNELS = {"meta": 0.34, "google": 0.26, "organic": 0.28, "email": 0.12}
MESSY_CHANNEL_LABELS = {"meta": ["meta", "Meta", "META ", "facebook"], "google": ["google", "Google Ads"], "organic": ["organic"], "email": ["email", "Email "]}


@dataclass(frozen=True)
class Product:
    product_id: str
    name: str
    category: str
    price: float
    unit_cost: float
    popularity: float
    return_rate: float
    launched_on: date


PRODUCTS = [
    # id, name, category, price, cost, popularity, return rate
    ("P001", "Linen Napkin Set", "Kitchen", 38.0, 12.5, 1.6, 0.02),
    ("P002", "Stoneware Mug Pair", "Kitchen", 32.0, 10.0, 2.2, 0.03),
    ("P003", "Oak Serving Board", "Kitchen", 64.0, 24.0, 1.1, 0.02),
    ("P004", "Cast Iron Skillet", "Kitchen", 79.0, 31.0, 0.9, 0.02),
    ("P005", "Ceramic Pour-Over Set", "Kitchen", 56.0, 21.0, 1.0, 0.04),
    ("P006", "Waffle Bath Towel", "Bath", 42.0, 13.0, 1.9, 0.03),
    ("P007", "Bamboo Bath Mat", "Bath", 36.0, 12.0, 1.2, 0.03),
    ("P008", "Hand Soap Refill Trio", "Bath", 28.0, 7.5, 2.4, 0.01),
    ("P009", "Linen Shower Curtain", "Bath", 89.0, 38.0, 0.6, 0.09),
    ("P010", "Wool Throw Blanket", "Living", 129.0, 52.0, 0.8, 0.04),
    ("P011", "Linen Throw", "Living", 98.0, 62.0, 1.0, 0.20),   # sells well, loses money after returns and ads
    ("P012", "Ceramic Table Lamp", "Living", 149.0, 66.0, 0.5, 0.07),
    ("P013", "Soy Candle Duo", "Living", 34.0, 9.0, 2.6, 0.01),
    ("P014", "Velvet Cushion Cover", "Living", 44.0, 15.0, 1.4, 0.05),
    ("P015", "Rattan Storage Basket", "Living", 58.0, 22.0, 0.9, 0.04),
    ("P016", "Outdoor String Lights", "Outdoor", 46.0, 16.0, 1.1, 0.06),
    ("P017", "Teak Planter", "Outdoor", 72.0, 29.0, 0.7, 0.03),
    ("P018", "Picnic Blanket", "Outdoor", 54.0, 19.0, 0.9, 0.03),
    ("P019", "Enamel Watering Can", "Outdoor", 39.0, 13.0, 0.8, 0.02),
    ("P020", "Gift Card", "Gifts", 50.0, 0.0, 0.7, 0.0),
]


def season(day: date) -> float:
    """Demand multiplier: weekly rhythm, growth trend, Black Friday and December peaks, summer dip."""
    weekday = [1.0, 0.95, 0.95, 1.0, 1.05, 1.2, 1.15][day.weekday()]
    trend = 1 + 0.35 * ((day - START).days / (END - START).days)
    month = {12: 1.45, 1: 0.8, 2: 0.85, 3: 0.95, 4: 1.0, 5: 1.0, 6: 0.9, 7: 0.85, 8: 0.9, 9: 1.0, 10: 1.1, 11: 1.35}[day.month]
    black_friday = 2.6 if day in (date(2026, 11, 27), date(2026, 11, 30)) else 1.0
    return weekday * trend * month * black_friday


def customer_hash(n: int) -> str:
    # Hash a synthetic identifier at source: downstream systems never see who the customer is.
    return hashlib.sha256(f"customer-{n}@example.invalid".encode()).hexdigest()


def generate(out: Path, seed: int = 42, base_orders_per_day: float = 42.0) -> dict[str, int]:
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    products = [Product(*p, launched_on=START - timedelta(days=200 + 13 * i)) for i, p in enumerate(PRODUCTS)]
    weights = [p.popularity for p in products]

    customers: list[dict] = []
    orders: list[dict] = []
    items: list[dict] = []
    refunds: list[dict] = []
    ads: list[dict] = []
    returning_pool: list[int] = []
    order_no = refund_no = 0

    day = START
    while day <= END:
        expected = base_orders_per_day * season(day)
        n_orders = max(0, int(rng.gauss(expected, math.sqrt(expected))))
        paid_orders = {"meta": 0, "google": 0}
        for _ in range(n_orders):
            channel = rng.choices(list(CHANNELS), weights=CHANNELS.values())[0]
            if returning_pool and rng.random() < (0.38 if channel in ("email", "organic") else 0.18):
                cust = rng.choice(returning_pool)
            else:
                cust = len(customers) + 1
                customers.append({
                    "customer_hash": customer_hash(cust),
                    "signed_up_at": f"{day} {rng.randint(6, 23):02d}:{rng.randint(0, 59):02d}:00",
                    "country": rng.choices(["US", "GB", "CA"], weights=[0.62, 0.28, 0.10])[0],
                    "acquisition_channel": channel,
                })
                returning_pool.append(cust)
            order_no += 1
            ordered_at = datetime.combine(day, datetime.min.time()) + timedelta(minutes=rng.randint(0, 1439))
            status = "cancelled" if rng.random() < 0.025 else "completed"
            subtotal = 0.0
            lines = rng.choices(products, weights=weights, k=rng.choices([1, 2, 3, 4], weights=[0.55, 0.28, 0.12, 0.05])[0])
            for line_no, product in enumerate(lines, start=1):
                qty = rng.choices([1, 2, 3], weights=[0.82, 0.14, 0.04])[0]
                price = product.price * (0.85 if day.month == 11 and day.day >= 26 else 1.0)  # Black Friday sale
                subtotal += qty * price
                items.append({"order_id": f"O{order_no:06d}", "line_number": line_no, "product_id": product.product_id,
                              "quantity": qty, "unit_price": f"{price:.2f}"})
                if status == "completed" and rng.random() < product.return_rate:
                    refund_no += 1
                    refunds.append({"refund_id": f"R{refund_no:05d}", "order_id": f"O{order_no:06d}", "line_number": line_no,
                                    "product_id": product.product_id,
                                    "refunded_at": (ordered_at + timedelta(days=rng.randint(4, 25))).isoformat(sep=" "),
                                    "amount": f"{qty * price:.2f}",
                                    "reason": rng.choice(["damaged", "not as described", "changed mind", "wrong item"])})
            discount = round(subtotal * rng.choice([0, 0, 0, 0.1, 0.15]), 2) if channel != "email" else round(subtotal * 0.1, 2)
            free_shipping = subtotal >= 75
            row = {"order_id": f"O{order_no:06d}", "customer_hash": customer_hash(cust), "ordered_at": ordered_at.isoformat(sep=" "),
                   "channel": rng.choice(MESSY_CHANNEL_LABELS[channel]), "status": status, "currency": "USD",
                   "discount_amount": f"{discount:.2f}", "shipping_charged": "0.00" if free_shipping else "6.95",
                   "shipping_cost": f"{rng.uniform(5.5, 9.5) + 1.2 * (len(lines) - 1):.2f}",
                   "_extracted_at": (ordered_at + timedelta(minutes=5)).isoformat(sep=" ")}
            orders.append(row)
            if rng.random() < 0.012:  # the source re-delivers some orders: same order, later extract
                orders.append({**row, "_extracted_at": (ordered_at + timedelta(hours=6)).isoformat(sep=" ")})
            if channel in paid_orders:
                paid_orders[channel] += 1

        for channel, cpa in (("meta", 21.0), ("google", 17.5)):  # spend follows the orders each channel drives
            for campaign, share in ((f"{channel}_prospecting", 0.65), (f"{channel}_retargeting", 0.35)):
                spend = paid_orders[channel] * cpa * share * rng.uniform(0.85, 1.15)
                impressions = int(spend * rng.uniform(55, 80))
                ads.append({"date": day.isoformat(), "channel": channel, "campaign": campaign, "spend": f"{spend:.2f}",
                            "impressions": impressions, "clicks": int(impressions * rng.uniform(0.008, 0.02))})
        day += timedelta(days=1)

    product_rows = [{"product_id": p.product_id, "product_name": f"  {p.name}" if i % 7 == 0 else p.name, "category": p.category,
                     "list_price": f"{p.price:.2f}", "unit_cost": f"{p.unit_cost:.2f}", "launched_on": p.launched_on.isoformat()}
                    for i, p in enumerate(products)]

    files = {"customers": customers, "orders": orders, "order_items": items, "refunds": refunds,
             "products": product_rows, "ad_spend_daily": ads}
    for name, rows in files.items():
        with open(out / f"{name}.csv", "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
    return {name: len(rows) for name, rows in files.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("data/landing"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    for name, count in generate(args.out, args.seed).items():
        print(f"{name:16s} {count:>7,} rows")


if __name__ == "__main__":
    main()

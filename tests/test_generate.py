import csv

from halden.generate import generate


def test_generation_is_deterministic(tmp_path):
    first = generate(tmp_path / "a", seed=7, base_orders_per_day=5)
    second = generate(tmp_path / "b", seed=7, base_orders_per_day=5)
    assert first == second
    assert (tmp_path / "a" / "orders.csv").read_text() == (tmp_path / "b" / "orders.csv").read_text()


def test_no_personal_data_and_valid_values(tmp_path):
    generate(tmp_path, seed=1, base_orders_per_day=5)
    with open(tmp_path / "customers.csv") as f:
        customers = list(csv.DictReader(f))
    assert set(customers[0]) == {"customer_hash", "signed_up_at", "country", "acquisition_channel"}
    assert all(len(c["customer_hash"]) == 64 for c in customers)  # SHA-256 hex, no raw identifiers
    with open(tmp_path / "order_items.csv") as f:
        assert all(int(r["quantity"]) > 0 and float(r["unit_price"]) >= 0 for r in csv.DictReader(f))


def test_source_contains_realistic_mess(tmp_path):
    generate(tmp_path, seed=42)
    with open(tmp_path / "orders.csv") as f:
        orders = list(csv.DictReader(f))
    assert len(orders) > len({o["order_id"] for o in orders}), "expected re-delivered duplicate orders"
    assert {"facebook", "Meta"} & {o["channel"] for o in orders}, "expected inconsistent channel labels"

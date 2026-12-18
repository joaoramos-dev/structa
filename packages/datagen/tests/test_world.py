from decimal import Decimal

from structa_datagen.world import World, generate_world


def _world(seed: int = 7) -> World:
    return generate_world(seed, customers=30, products=15, orders=60)


def test_same_seed_gives_identical_world() -> None:
    assert _world(7) == _world(7)


def test_different_seed_gives_different_world() -> None:
    assert _world(7) != _world(8)


def test_requested_sizes() -> None:
    world = _world()

    assert (len(world.customers), len(world.products), len(world.orders)) == (30, 15, 60)


def test_emails_are_unique_and_use_the_reserved_domain() -> None:
    emails = [c.email for c in _world().customers]

    assert len(set(emails)) == len(emails)
    assert all(e.endswith("@example.com") for e in emails)


def test_text_fields_never_contain_the_delimiters_used_by_legacy_systems() -> None:
    world = _world()
    texts = [c.first_name for c in world.customers] + [c.last_name for c in world.customers]
    texts += [c.address.street for c in world.customers] + [c.address.city for c in world.customers]
    texts += [o.ship_address.street for o in world.orders]

    assert not [t for t in texts if any(d in t for d in "|;,")]


def test_order_lines_add_up_to_the_subtotal_and_total() -> None:
    world = _world()
    for order in world.orders:
        lines = [i for i in world.items if i.order_id == order.id]
        assert lines, f"order {order.id} has no lines"
        assert sum((i.line_total for i in lines), Decimal(0)) == order.subtotal
        assert order.total == order.subtotal + order.shipping_fee - order.discount


def test_line_total_applies_the_line_discount() -> None:
    for item in _world().items:
        gross = item.unit_price * item.quantity
        expected = (gross * (100 - item.discount_pct) / 100).quantize(Decimal("0.01"))
        assert item.line_total == expected


def test_shipments_exist_only_for_shipped_or_delivered_orders() -> None:
    world = _world()
    status = {o.id: o.status for o in world.orders}

    assert {status[s.order_id] for s in world.shipments} <= {"shipped", "delivered"}
    for shipment in world.shipments:
        delivered = status[shipment.order_id] == "delivered"
        assert (shipment.delivered_on is not None) == delivered
        if shipment.delivered_on is not None:
            assert shipment.delivered_on >= shipment.shipped_on


def test_every_non_pending_order_has_one_payment() -> None:
    world = _world()
    paid = sorted(p.order_id for p in world.payments)

    assert paid == sorted(o.id for o in world.orders if o.status != "pending")


def test_foreign_keys_point_to_existing_entities() -> None:
    world = _world()
    customers = {c.id for c in world.customers}
    products = {p.id for p in world.products}

    assert {o.customer_id for o in world.orders} <= customers
    assert {i.product_id for i in world.items} <= products


def test_dates_are_fixed_not_relative_to_today() -> None:
    world = _world()

    assert all(2020 <= o.placed_at.year <= 2024 for o in world.orders)

"""Canonical world of a fictional online store.

Every legacy and target system renders this same world in its own way. All
randomness comes from one seed, and dates are fixed, so the output is identical
on every run (for a given Faker version, which uv.lock pins).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from faker import Faker

CENT = Decimal("0.01")
CATEGORIES = ("electronics", "home", "sports", "books", "toys", "beauty")
SEGMENTS = ("retail", "wholesale", "vip")
STATUSES = ("pending", "paid", "shipped", "delivered", "cancelled")
CHANNELS = ("web", "app", "store")
CARRIERS = ("correios", "jadlog", "loggi", "azul_cargo")
SERVICES = ("standard", "express")
METHODS = ("credit_card", "debit_card", "pix", "boleto")
_EPOCH = datetime(2020, 1, 1)
_SPAN_DAYS = 4 * 365


def _money(value: Decimal | float) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def _clean(text: str) -> str:
    """Remove the delimiters legacy systems use inside packed fields."""
    for char in "|;,":
        text = text.replace(char, "")
    return " ".join(text.split())


@dataclass(frozen=True)
class Address:
    street: str
    number: str
    complement: str | None
    district: str
    city: str
    state: str
    zip: str


@dataclass(frozen=True)
class Customer:
    id: int
    first_name: str
    last_name: str
    email: str
    phone_area: str
    phone_number: str
    birth_date: date
    cpf: str
    rg: str
    mother_name: str
    gender: str
    created_at: datetime
    updated_at: datetime
    address: Address
    is_active: bool
    marketing_opt_in: bool
    segment: str
    credit_limit: Decimal
    preferred_language: str
    loyalty_points: int


@dataclass(frozen=True)
class Product:
    id: int
    sku: str
    name: str
    description: str
    brand: str
    category: str
    subcategory: int
    price: Decimal
    cost: Decimal
    weight_g: int
    height_mm: int
    width_mm: int
    depth_mm: int
    is_active: bool
    stock_qty: int
    reorder_point: int
    created_on: date
    supplier_id: int
    ncm: str
    icms_rate: Decimal


@dataclass(frozen=True)
class Order:
    id: int
    customer_id: int
    placed_at: datetime
    status: str
    channel: str
    subtotal: Decimal
    shipping_fee: Decimal
    discount: Decimal
    total: Decimal
    tax: Decimal
    ship_address: Address
    bill_address: Address
    coupon_code: str | None
    notes: str | None
    is_gift: bool
    sales_rep_id: int
    invoice_number: str
    source_ip: str
    cancel_reason: str | None


@dataclass(frozen=True)
class OrderItem:
    id: int
    order_id: int
    line_no: int
    product_id: int
    quantity: int
    unit_price: Decimal
    discount_pct: int
    line_total: Decimal
    warehouse: str
    backorder: bool


@dataclass(frozen=True)
class Shipment:
    id: int
    order_id: int
    carrier: str
    service: str
    tracking_code: str
    shipped_on: date
    delivered_on: date | None
    estimated_on: date
    weight_g: int
    cost: Decimal
    signature_required: bool


@dataclass(frozen=True)
class Payment:
    id: int
    order_id: int
    method: str
    installments: int
    amount: Decimal
    paid_at: datetime
    status: str
    auth_code: str
    card_last4: str | None
    gateway_ref: str


@dataclass(frozen=True)
class World:
    customers: tuple[Customer, ...]
    products: tuple[Product, ...]
    orders: tuple[Order, ...]
    items: tuple[OrderItem, ...]
    shipments: tuple[Shipment, ...]
    payments: tuple[Payment, ...]


class _Builder:
    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.fake = Faker("pt_BR")
        self.fake.seed_instance(seed)

    def digits(self, n: int) -> str:
        return "".join(self.rng.choice("0123456789") for _ in range(n))

    def moment(self) -> datetime:
        return _EPOCH + timedelta(seconds=self.rng.randrange(_SPAN_DAYS * 86400))

    def address(self) -> Address:
        zip_digits = self.digits(8)
        return Address(
            street=_clean(self.fake.street_name()),
            number=str(self.rng.randint(1, 3999)),
            complement=self.rng.choice([None, None, f"Apto {self.rng.randint(11, 304)}"]),
            district=_clean(self.fake.bairro()),
            city=_clean(self.fake.city()),
            state=self.fake.estado_sigla(),
            zip=f"{zip_digits[:5]}-{zip_digits[5:]}",
        )

    def customer(self, cid: int) -> Customer:
        created = self.moment()
        return Customer(
            id=cid,
            first_name=_clean(self.fake.first_name()),
            last_name=_clean(self.fake.last_name()),
            email=f"{self.fake.user_name()}{cid}@example.com",
            phone_area=str(self.rng.randint(11, 99)),
            phone_number="9" + self.digits(8),
            birth_date=date(1950, 1, 1) + timedelta(days=self.rng.randrange(365 * 55)),
            cpf=self.fake.cpf(),
            rg=self.digits(9),
            mother_name=_clean(f"{self.fake.first_name_female()} {self.fake.last_name()}"),
            gender=self.rng.choice(["F", "M", "X"]),
            created_at=created,
            updated_at=created + timedelta(days=self.rng.randint(0, 400)),
            address=self.address(),
            is_active=self.rng.random() < 0.85,
            marketing_opt_in=self.rng.random() < 0.4,
            segment=self.rng.choices(SEGMENTS, weights=[80, 15, 5])[0],
            credit_limit=Decimal(self.rng.randint(5, 100) * 100),
            preferred_language=self.rng.choices(["pt", "en"], weights=[90, 10])[0],
            loyalty_points=self.rng.randint(0, 5000),
        )

    def product(self, pid: int) -> Product:
        price = _money(self.rng.uniform(9.9, 2500))
        word = _clean(self.fake.word()).capitalize()
        return Product(
            id=pid,
            sku=f"SKU-{pid:05d}",
            name=f"{word} {self.rng.choice(['Pro', 'Max', 'Lite', 'Plus', 'Basic'])}",
            description=_clean(self.fake.sentence(nb_words=10)),
            brand=_clean(self.fake.last_name()) + " " + self.rng.choice(["Ltda", "Co", "Brasil"]),
            category=self.rng.choice(CATEGORIES),
            subcategory=self.rng.randint(1, 5),
            price=price,
            cost=_money(price * Decimal(str(self.rng.uniform(0.35, 0.8)))),
            weight_g=self.rng.randint(80, 25000),
            height_mm=self.rng.randint(20, 1200),
            width_mm=self.rng.randint(20, 900),
            depth_mm=self.rng.randint(10, 800),
            is_active=self.rng.random() < 0.9,
            stock_qty=self.rng.randint(0, 900),
            reorder_point=self.rng.randint(5, 50),
            created_on=(_EPOCH - timedelta(days=self.rng.randint(0, 900))).date(),
            supplier_id=self.rng.randint(100, 140),
            ncm=self.digits(8),
            icms_rate=self.rng.choice([Decimal("0.07"), Decimal("0.12"), Decimal("0.18")]),
        )


def generate_world(seed: int, *, customers: int, products: int, orders: int) -> World:
    b = _Builder(seed)
    customer_list = tuple(b.customer(i) for i in range(1, customers + 1))
    product_list = tuple(b.product(i) for i in range(1, products + 1))

    order_list: list[Order] = []
    item_list: list[OrderItem] = []
    shipment_list: list[Shipment] = []
    payment_list: list[Payment] = []

    for oid in range(1, orders + 1):
        customer = b.rng.choice(customer_list)
        placed = b.moment().replace(second=0)
        status = b.rng.choices(STATUSES, weights=[10, 15, 20, 45, 10])[0]

        lines: list[OrderItem] = []
        for line_no in range(1, b.rng.randint(1, 4) + 1):
            product = b.rng.choice(product_list)
            quantity = b.rng.randint(1, 5)
            pct = b.rng.choice([0, 0, 0, 5, 10, 15, 20])
            line_total = (product.price * quantity * (100 - pct) / 100).quantize(CENT)
            lines.append(
                OrderItem(
                    id=len(item_list) + len(lines) + 1,
                    order_id=oid,
                    line_no=line_no,
                    product_id=product.id,
                    quantity=quantity,
                    unit_price=product.price,
                    discount_pct=pct,
                    line_total=line_total,
                    warehouse=b.rng.choice(["SP01", "RJ02", "PE03"]),
                    backorder=b.rng.random() < 0.05,
                )
            )
        item_list.extend(lines)

        subtotal = sum((i.line_total for i in lines), Decimal(0))
        coupon = b.rng.choice([None, None, None, f"PROMO{b.rng.randint(10, 99)}"])
        discount = _money(subtotal * Decimal("0.10")) if coupon else Decimal("0.00")
        fee = _money(b.rng.choice([0, 0, 14.9, 19.9, 29.9, 49.9]))
        same_address = b.rng.random() < 0.7
        ship = customer.address if same_address else b.address()
        order_list.append(
            Order(
                id=oid,
                customer_id=customer.id,
                placed_at=placed,
                status=status,
                channel=b.rng.choices(CHANNELS, weights=[60, 30, 10])[0],
                subtotal=subtotal,
                shipping_fee=fee,
                discount=discount,
                total=subtotal + fee - discount,
                tax=_money(subtotal * Decimal("0.09")),
                ship_address=ship,
                bill_address=customer.address,
                coupon_code=coupon,
                notes=b.rng.choice([None, None, None, "Deixar na portaria", "Ligar antes"]),
                is_gift=b.rng.random() < 0.1,
                sales_rep_id=b.rng.randint(1, 12),
                invoice_number=b.digits(9),
                source_ip=b.fake.ipv4_private(),
                cancel_reason=b.rng.choice(["stock", "customer", "fraud"])
                if status == "cancelled"
                else None,
            )
        )

        if status in {"shipped", "delivered"}:
            shipped = (placed + timedelta(days=b.rng.randint(1, 4))).date()
            estimated = shipped + timedelta(days=b.rng.randint(3, 10))
            delivered = (
                shipped + timedelta(days=b.rng.randint(1, 12)) if status == "delivered" else None
            )
            shipment_list.append(
                Shipment(
                    id=len(shipment_list) + 1,
                    order_id=oid,
                    carrier=b.rng.choice(CARRIERS),
                    service=b.rng.choices(SERVICES, weights=[75, 25])[0],
                    tracking_code=f"BR{b.digits(9)}{b.rng.choice('ABCDE')}",
                    shipped_on=shipped,
                    delivered_on=delivered,
                    estimated_on=estimated,
                    weight_g=b.rng.randint(150, 30000),
                    cost=_money(b.rng.uniform(8, 120)),
                    signature_required=b.rng.random() < 0.2,
                )
            )

        if status != "pending":
            method = b.rng.choices(METHODS, weights=[50, 10, 30, 10])[0]
            card = method in {"credit_card", "debit_card"}
            payment_list.append(
                Payment(
                    id=len(payment_list) + 1,
                    order_id=oid,
                    method=method,
                    installments=b.rng.randint(1, 10) if method == "credit_card" else 1,
                    amount=subtotal + fee - discount,
                    paid_at=placed + timedelta(seconds=b.rng.randint(30, 7200)),
                    status="refunded" if status == "cancelled" else "approved",
                    auth_code=b.digits(6),
                    card_last4=b.digits(4) if card else None,
                    gateway_ref=f"gw_{b.digits(12)}",
                )
            )

    return World(
        customers=customer_list,
        products=product_list,
        orders=tuple(order_list),
        items=tuple(item_list),
        shipments=tuple(shipment_list),
        payments=tuple(payment_list),
    )

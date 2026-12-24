"""Agent pairs: two stores on the same invented legacy product, "Balcao" (ADR 0007).

``loja_c`` teaches corrections and ``loja_d`` measures whether remembering them helps.
Many column names and codes say nothing by themselves (``VL1``, status ``50``), so only
someone who knows the system can map them.

- Conventions both stores share carry the tag ``shared`` in the gold standards.
- Conventions that ``loja_d`` changed carry the tag ``swapped``. There the schema
  documents the codes, so following the memory instead of the document is a mistake.

Target ``plataforma_z``: the same English schema for both stores.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from structa_core.schema import ColumnType as T
from structa_datagen import fmt
from structa_datagen.spec import Col, Getter, PairSpec, SystemSpec, TableSpec, col, fk
from structa_datagen.world import World

# The same in both stores.
TIER = {"vip": "1", "retail": "2", "wholesale": "3"}
GROUP = {
    "toys": "A",
    "books": "B",
    "home": "C",
    "beauty": "D",
    "electronics": "E",
    "sports": "F",
}
STATUS = {"pending": "10", "cancelled": "20", "paid": "30", "delivered": "40", "shipped": "50"}
CHANNEL = {"store": "K", "web": "L", "app": "M"}
CARRIER = {"loggi": "T1", "correios": "T2", "azul_cargo": "T3", "jadlog": "T4"}
METHOD = {"pix": "1", "boleto": "2", "debit_card": "3", "credit_card": "4"}
RECEIPT_STATUS = {"refunded": "1", "approved": "2"}


@dataclass(frozen=True)
class Store:
    """What differs between two installations of the same product."""

    system: str
    tables: dict[str, str]
    name: Callable[[str, str], str]
    active: dict[bool, str]
    language: dict[str, str]
    cancel: dict[str, str]
    service: dict[str, str]
    # Data dictionary, only for the columns that have one.
    documents: dict[str, str]


_RENAMED = {
    "NOM": "NOME",
    "DOC": "CGC",
    "CLS": "CLASSE",
    "IDI": "IDIOMA",
    "LIM": "LIMITE",
    "GRP": "GRUPO",
    "QTD": "QTDE",
    "DTH": "DATA_HORA",
    "CAN": "CANAL",
    "MOT": "MOTIVO",
    "TRP": "TRANSP",
    "SRV": "SERVICO",
    "RAS": "RASTRO",
    "FRM": "FORMA",
    "VLU": "VL_UNIT",
}
_SUFFIX = {
    "PES": "PES",
    "ITM": "PRD",
    "VDA": "VEN",
    "ITV": "VIT",
    "ENT": "REM",
    "REC": "RCB",
}


def _suffixed(prefix: str, field: str) -> str:
    # A field that points to another table carries that table's name in both stores.
    return f"{_RENAMED.get(field, _SUFFIX.get(field, field))}_{_SUFFIX[prefix]}"


LOJA_C = Store(
    system="loja_c",
    tables={
        "PES": "CAD_PES",
        "ITM": "CAD_ITM",
        "VDA": "MOV_VDA",
        "ITV": "MOV_ITV",
        "ENT": "MOV_ENT",
        "REC": "MOV_REC",
    },
    name=lambda prefix, field: f"{prefix}_{field}",
    active={True: "1", False: "2"},
    language={"pt": "1", "en": "2"},
    cancel={"stock": "1", "customer": "2", "fraud": "3"},
    service={"standard": "1", "express": "2"},
    documents={},
)
LOJA_D = Store(
    system="loja_d",
    tables={
        "PES": "PESSOA",
        "ITM": "PRODUTO",
        "VDA": "VENDA",
        "ITV": "VENDA_ITEM",
        "ENT": "REMESSA",
        "REC": "RECEBIMENTO",
    },
    name=_suffixed,
    active={True: "2", False: "1"},
    language={"pt": "2", "en": "1"},
    cancel={"stock": "3", "customer": "1", "fraud": "2"},
    service={"standard": "2", "express": "1"},
    documents={
        "PES.SIT": "1 = inativo, 2 = ativo",
        "PES.IDI": "1 = inglês, 2 = português",
        "ITM.SIT": "1 = inativo, 2 = ativo",
        "VDA.MOT": "1 = desistência do cliente, 2 = fraude, 3 = falta de estoque",
        "ENT.SRV": "1 = expresso, 2 = normal",
    },
)


def _hectograms(grams: int) -> int:
    return int((Decimal(grams) / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _source(store: Store) -> SystemSpec:
    def c(prefix: str, field: str, type_: T, get: Getter, key: bool = False) -> Col:
        return col(
            store.name(prefix, field),
            type_,
            get,
            nullable=not key,
            description=store.documents.get(f"{prefix}.{field}"),
        )

    def ref(prefix: str, field: str) -> tuple[str, str]:
        return store.tables[prefix], store.name(prefix, field)

    def table(
        prefix: str,
        entities: Callable[[World], Sequence[Any]],
        key: str,
        columns: tuple[Col, ...],
        links: dict[str, str] | None = None,
    ) -> TableSpec:
        keys = {"PES": "COD", "ITM": "COD", "VDA": "NUM"}
        return TableSpec(
            name=store.tables[prefix],
            entities=entities,
            primary_key=(store.name(prefix, key),),
            foreign_keys=tuple(
                fk(store.name(prefix, field), *ref(other, keys[other]))
                for field, other in (links or {}).items()
            ),
            columns=columns,
        )

    people = table(
        "PES",
        lambda w: w.customers,
        "COD",
        (
            c("PES", "COD", T.INTEGER, lambda p: str(p.id), True),
            c("PES", "NOM", T.TEXT, lambda p: f"{p.first_name} {p.last_name}"),
            c("PES", "MAIL", T.TEXT, lambda p: p.email),
            c("PES", "DOC", T.TEXT, lambda p: p.cpf),
            c("PES", "DT1", T.TEXT, lambda p: fmt.strf(p.birth_date, "%d/%m/%Y")),
            c("PES", "DT2", T.TEXT, lambda p: fmt.strf(p.created_at, "%d/%m/%Y")),
            c("PES", "CID", T.TEXT, lambda p: p.address.city),
            c("PES", "UF", T.TEXT, lambda p: p.address.state),
            c("PES", "SIT", T.TEXT, lambda p: store.active[p.is_active]),
            c("PES", "CLS", T.TEXT, lambda p: TIER[p.segment]),
            c("PES", "IDI", T.TEXT, lambda p: store.language[p.preferred_language]),
            c("PES", "LIM", T.INTEGER, lambda p: fmt.cents(p.credit_limit)),
            c("PES", "OBS", T.TEXT, lambda p: "Cliente antigo" if p.id % 9 == 0 else None),
            c("PES", "USU", T.TEXT, lambda p: f"U{p.id % 5:02d}"),
        ),
    )
    items = table(
        "ITM",
        lambda w: w.products,
        "COD",
        (
            c("ITM", "COD", T.INTEGER, lambda p: str(p.id), True),
            c("ITM", "REF", T.TEXT, lambda p: p.sku),
            c("ITM", "NOM", T.TEXT, lambda p: p.name),
            c("ITM", "GRP", T.TEXT, lambda p: GROUP[p.category]),
            c("ITM", "VL1", T.DECIMAL, lambda p: fmt.money(p.cost)),
            c("ITM", "VL2", T.DECIMAL, lambda p: fmt.money(p.price)),
            c("ITM", "PESO", T.INTEGER, lambda p: str(_hectograms(p.weight_g))),
            c("ITM", "SIT", T.TEXT, lambda p: store.active[p.is_active]),
            c("ITM", "QTD", T.INTEGER, lambda p: str(p.stock_qty)),
            c("ITM", "FOR", T.INTEGER, lambda p: str(p.supplier_id)),
            c("ITM", "NCM", T.TEXT, lambda p: p.ncm),
        ),
    )
    sales = table(
        "VDA",
        lambda w: w.orders,
        "NUM",
        (
            c("VDA", "NUM", T.INTEGER, lambda o: str(o.id), True),
            c("VDA", "PES", T.INTEGER, lambda o: str(o.customer_id)),
            c("VDA", "DTH", T.TEXT, lambda o: fmt.strf(o.placed_at, "%d/%m/%Y %H:%M")),
            c("VDA", "SIT", T.TEXT, lambda o: STATUS[o.status]),
            c("VDA", "CAN", T.TEXT, lambda o: CHANNEL[o.channel]),
            c("VDA", "VL1", T.DECIMAL, lambda o: fmt.money(o.discount)),
            c("VDA", "VL2", T.DECIMAL, lambda o: fmt.money(o.subtotal)),
            c("VDA", "VL3", T.DECIMAL, lambda o: fmt.money(o.total)),
            c("VDA", "VL4", T.DECIMAL, lambda o: fmt.money(o.shipping_fee)),
            c(
                "VDA",
                "MOT",
                T.TEXT,
                lambda o: store.cancel[o.cancel_reason] if o.cancel_reason else None,
            ),
            c("VDA", "CUP", T.TEXT, lambda o: o.coupon_code),
            c("VDA", "NF", T.TEXT, lambda o: o.invoice_number),
            c("VDA", "VEND", T.INTEGER, lambda o: str(o.sales_rep_id)),
        ),
        {"PES": "PES"},
    )
    lines = table(
        "ITV",
        lambda w: w.items,
        "COD",
        (
            c("ITV", "COD", T.INTEGER, lambda i: str(i.id), True),
            c("ITV", "VDA", T.INTEGER, lambda i: str(i.order_id)),
            c("ITV", "SEQ", T.INTEGER, lambda i: str(i.line_no)),
            c("ITV", "ITM", T.INTEGER, lambda i: str(i.product_id)),
            c("ITV", "QTD", T.INTEGER, lambda i: str(i.quantity)),
            c("ITV", "VLU", T.INTEGER, lambda i: fmt.cents(i.unit_price)),
            c("ITV", "VLT", T.DECIMAL, lambda i: fmt.money(i.line_total)),
            c("ITV", "DEP", T.TEXT, lambda i: i.warehouse),
        ),
        {"VDA": "VDA", "ITM": "ITM"},
    )
    parcels = table(
        "ENT",
        lambda w: w.shipments,
        "COD",
        (
            c("ENT", "COD", T.INTEGER, lambda s: str(s.id), True),
            c("ENT", "VDA", T.INTEGER, lambda s: str(s.order_id)),
            c("ENT", "TRP", T.TEXT, lambda s: CARRIER[s.carrier]),
            c("ENT", "SRV", T.TEXT, lambda s: store.service[s.service]),
            c("ENT", "RAS", T.TEXT, lambda s: s.tracking_code),
            c("ENT", "DT1", T.TEXT, lambda s: fmt.strf(s.estimated_on, "%d/%m/%Y")),
            c("ENT", "DT2", T.TEXT, lambda s: fmt.strf(s.shipped_on, "%d/%m/%Y")),
            c("ENT", "DT3", T.TEXT, lambda s: fmt.strf(s.delivered_on, "%d/%m/%Y")),
        ),
        {"VDA": "VDA"},
    )
    receipts = table(
        "REC",
        lambda w: w.payments,
        "COD",
        (
            c("REC", "COD", T.INTEGER, lambda p: str(p.id), True),
            c("REC", "VDA", T.INTEGER, lambda p: str(p.order_id)),
            c("REC", "FRM", T.TEXT, lambda p: METHOD[p.method]),
            c("REC", "PAR", T.INTEGER, lambda p: str(p.installments)),
            c("REC", "VLR", T.INTEGER, lambda p: fmt.cents(p.amount)),
            c("REC", "DAT", T.TEXT, lambda p: fmt.strf(p.paid_at, "%d/%m/%Y")),
            c("REC", "SIT", T.TEXT, lambda p: RECEIPT_STATUS[p.status]),
            c("REC", "AUT", T.TEXT, lambda p: p.auth_code),
            c("REC", "NSU", T.TEXT, lambda p: p.gateway_ref),
        ),
        {"VDA": "VDA"},
    )
    return SystemSpec(system=store.system, tables=(people, items, sales, lines, parcels, receipts))


def _target() -> SystemSpec:
    members = TableSpec(
        name="members",
        entities=lambda w: w.customers,
        primary_key=("member_id",),
        columns=(
            col("member_id", T.INTEGER, lambda c: str(c.id), nullable=False),
            col("full_name", T.TEXT, lambda c: f"{c.first_name} {c.last_name}"),
            col("email", T.TEXT, lambda c: c.email),
            col("tax_number", T.TEXT, lambda c: c.cpf),
            col("born_on", T.DATE, lambda c: fmt.iso_date(c.birth_date)),
            col("joined_on", T.DATE, lambda c: fmt.iso_date(c.created_at.date())),
            col("city", T.TEXT, lambda c: c.address.city),
            col("region", T.TEXT, lambda c: c.address.state),
            col("active", T.BOOLEAN, lambda c: fmt.boolean(c.is_active)),
            col("tier", T.TEXT, lambda c: c.segment),
            col("language", T.TEXT, lambda c: c.preferred_language),
            col("credit_limit", T.DECIMAL, lambda c: fmt.money(c.credit_limit)),
        ),
    )
    goods = TableSpec(
        name="goods",
        entities=lambda w: w.products,
        primary_key=("good_id",),
        columns=(
            col("good_id", T.INTEGER, lambda p: str(p.id), nullable=False),
            col("sku", T.TEXT, lambda p: p.sku),
            col("title", T.TEXT, lambda p: p.name),
            col("category", T.TEXT, lambda p: p.category),
            col("cost", T.DECIMAL, lambda p: fmt.money(p.cost)),
            col("price", T.DECIMAL, lambda p: fmt.money(p.price)),
            col(
                "weight_kg",
                T.DECIMAL,
                lambda p: fmt.rounded(Decimal(_hectograms(p.weight_g)) / 10, 1),
            ),
            col("available", T.BOOLEAN, lambda p: fmt.boolean(p.is_active)),
            col("stock", T.INTEGER, lambda p: str(p.stock_qty)),
        ),
    )
    sales = TableSpec(
        name="sales",
        entities=lambda w: w.orders,
        primary_key=("sale_id",),
        foreign_keys=(fk("member_id", "members", "member_id"),),
        columns=(
            col("sale_id", T.INTEGER, lambda o: str(o.id), nullable=False),
            col("member_id", T.INTEGER, lambda o: str(o.customer_id), nullable=False),
            col("sold_at", T.TIMESTAMP, lambda o: fmt.iso_ts(o.placed_at)),
            col("status", T.TEXT, lambda o: o.status),
            col("channel", T.TEXT, lambda o: o.channel),
            col("subtotal", T.DECIMAL, lambda o: fmt.money(o.subtotal)),
            col("shipping", T.DECIMAL, lambda o: fmt.money(o.shipping_fee)),
            col("discount", T.DECIMAL, lambda o: fmt.money(o.discount)),
            col("total", T.DECIMAL, lambda o: fmt.money(o.total)),
            col("cancel_reason", T.TEXT, lambda o: o.cancel_reason),
            col("coupon", T.TEXT, lambda o: o.coupon_code),
            col("currency", T.TEXT, lambda o: "BRL", nullable=False),
        ),
    )
    lines = TableSpec(
        name="sale_lines",
        entities=lambda w: w.items,
        primary_key=("line_id",),
        foreign_keys=(fk("sale_id", "sales", "sale_id"), fk("good_id", "goods", "good_id")),
        columns=(
            col("line_id", T.INTEGER, lambda i: str(i.id), nullable=False),
            col("sale_id", T.INTEGER, lambda i: str(i.order_id), nullable=False),
            col("position", T.INTEGER, lambda i: str(i.line_no)),
            col("good_id", T.INTEGER, lambda i: str(i.product_id)),
            col("quantity", T.INTEGER, lambda i: str(i.quantity)),
            col("unit_price", T.DECIMAL, lambda i: fmt.money(i.unit_price)),
            col("line_total", T.DECIMAL, lambda i: fmt.money(i.line_total)),
        ),
    )
    parcels = TableSpec(
        name="parcels",
        entities=lambda w: w.shipments,
        primary_key=("parcel_id",),
        foreign_keys=(fk("sale_id", "sales", "sale_id"),),
        columns=(
            col("parcel_id", T.INTEGER, lambda s: str(s.id), nullable=False),
            col("sale_id", T.INTEGER, lambda s: str(s.order_id), nullable=False),
            col("carrier", T.TEXT, lambda s: s.carrier),
            col("service", T.TEXT, lambda s: s.service),
            col("tracking", T.TEXT, lambda s: s.tracking_code),
            col("shipped_on", T.DATE, lambda s: fmt.iso_date(s.shipped_on)),
            col("delivered_on", T.DATE, lambda s: fmt.iso_date(s.delivered_on)),
        ),
    )
    receipts = TableSpec(
        name="receipts",
        entities=lambda w: w.payments,
        primary_key=("receipt_id",),
        foreign_keys=(fk("sale_id", "sales", "sale_id"),),
        columns=(
            col("receipt_id", T.INTEGER, lambda p: str(p.id), nullable=False),
            col("sale_id", T.INTEGER, lambda p: str(p.order_id), nullable=False),
            col("method", T.TEXT, lambda p: p.method),
            col("installments", T.INTEGER, lambda p: str(p.installments)),
            col("amount", T.DECIMAL, lambda p: fmt.money(p.amount)),
            col("received_on", T.DATE, lambda p: fmt.iso_date(p.paid_at.date())),
            col("status", T.TEXT, lambda p: p.status),
            col("gateway_ref", T.TEXT, lambda p: p.gateway_ref),
        ),
    )
    return SystemSpec(
        system="plataforma_z", tables=(members, goods, sales, lines, parcels, receipts)
    )


_SIZES = {"customers": 60, "products": 30, "orders": 100}

PAIR_C = PairSpec(
    name="loja_c__plataforma_z",
    split="agent",
    seed=20250317,
    source=_source(LOJA_C),
    target=_target(),
    sizes=_SIZES,
)
PAIR_D = PairSpec(
    name="loja_d__plataforma_z",
    split="agent",
    seed=20250622,
    source=_source(LOJA_D),
    target=_target(),
    sizes=_SIZES,
)

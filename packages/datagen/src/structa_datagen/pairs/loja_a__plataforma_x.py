"""Development pair.

Source ``loja_a``: legacy ERP with English abbreviated names (CUST_FST_NM),
text-encoded dates, cents, imperial units, Y/N flags, packed address fields,
redundant and internal columns, and an audit table with no counterpart.

Target ``plataforma_x``: modern snake_case schema.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from structa_core.schema import ColumnType as T
from structa_datagen import fmt
from structa_datagen.spec import PairSpec, SystemSpec, TableSpec, col, fk
from structa_datagen.world import Address, Customer, Product

LB_TO_KG = Decimal("0.45359237")
IN_TO_CM = Decimal("2.54")
OZ_TO_KG = Decimal("0.028349523125")

CATEGORY_CODES = {
    "electronics": "ELE",
    "home": "HOM",
    "sports": "SPT",
    "books": "BOK",
    "toys": "TOY",
    "beauty": "BTY",
}
SEGMENT_CODES = {"retail": "R", "wholesale": "W", "vip": "V"}
STATUS_CODES = {"pending": "P", "paid": "A", "shipped": "S", "delivered": "D", "cancelled": "C"}
CHANNEL_CODES = {"web": "W", "app": "M", "store": "S"}
CARRIER_CODES = {"correios": "CORR", "jadlog": "JADL", "loggi": "LOGG", "azul_cargo": "AZUL"}
SERVICE_CODES = {"standard": "STD", "express": "EXP"}
METHOD_CODES = {"credit_card": "CC", "debit_card": "DC", "pix": "PX", "boleto": "BL"}
PAYMENT_STATUS_CODES = {"approved": "APR", "refused": "REF", "refunded": "RFD"}
LANGUAGE = {"pt": ("PT", "pt-BR"), "en": ("EN", "en-US")}


def _lb(p: Product) -> str:
    return fmt.rounded(Decimal(p.weight_g) / (LB_TO_KG * 1000), 4)


def _inches(mm: int) -> str:
    return fmt.rounded(Decimal(mm) / (IN_TO_CM * 10), 2)


def _oz(grams: int) -> str:
    return fmt.rounded(Decimal(grams) / (OZ_TO_KG * 1000), 2)


def _street_line(a: Address) -> str:
    return f"{a.street}, {a.number}"


def _packed(a: Address) -> str:
    return f"{_street_line(a)}|{a.city}|{a.state}|{a.zip}"


def _age(c: Customer) -> str:
    ref = date(2024, 12, 31)
    years = ref.year - c.birth_date.year
    if (ref.month, ref.day) < (c.birth_date.month, c.birth_date.day):
        years -= 1
    return str(years)


def _source() -> SystemSpec:
    customers = TableSpec(
        name="CUST_MSTR",
        entities=lambda w: w.customers,
        primary_key=("CUST_ID",),
        columns=(
            col("CUST_ID", T.INTEGER, lambda c: str(c.id), nullable=False),
            col("CUST_FST_NM", T.TEXT, lambda c: c.first_name),
            col("CUST_LST_NM", T.TEXT, lambda c: c.last_name),
            col("CUST_NM_UPPR", T.TEXT, lambda c: f"{c.first_name} {c.last_name}".upper()),
            col("CUST_EMAIL_ADDR", T.TEXT, lambda c: c.email),
            col("PHN_NBR", T.TEXT, lambda c: c.phone_area + c.phone_number),
            col("FAX_NBR", T.TEXT, lambda c: None),
            col("BRTH_DT", T.TEXT, lambda c: fmt.strf(c.birth_date, "%d/%m/%Y")),
            col("CUST_AGE_YRS", T.INTEGER, _age),
            col("GNDR_CD", T.TEXT, lambda c: c.gender),
            col("TAX_ID", T.TEXT, lambda c: c.cpf.replace(".", "").replace("-", "")),
            col("CRT_TS", T.TEXT, lambda c: fmt.strf(c.created_at, "%Y%m%d%H%M%S")),
            col("ADDR_LN1", T.TEXT, lambda c: _street_line(c.address)),
            col("ADDR_LN2", T.TEXT, lambda c: c.address.complement),
            col("NBRHD_NM", T.TEXT, lambda c: c.address.district),
            col("ADDR_CITY", T.TEXT, lambda c: c.address.city),
            col("ADDR_ST", T.TEXT, lambda c: c.address.state),
            col("ADDR_ZIP_CD", T.TEXT, lambda c: c.address.zip),
            col("ACTV_FLG", T.TEXT, lambda c: fmt.flag(c.is_active, "Y", "N")),
            col("MKT_OPT_IN", T.TEXT, lambda c: fmt.flag(c.marketing_opt_in, "Y", "N")),
            col("CUST_SEG_CD", T.TEXT, lambda c: SEGMENT_CODES[c.segment]),
            col("CR_LMT_AMT", T.DECIMAL, lambda c: fmt.money(c.credit_limit)),
            col("PREF_LANG_CD", T.TEXT, lambda c: LANGUAGE[c.preferred_language][0]),
            col("LYLTY_PTS", T.INTEGER, lambda c: str(c.loyalty_points)),
            col("REC_STS_CD", T.TEXT, lambda c: "A"),
            col("BATCH_ID", T.TEXT, lambda c: f"B{c.created_at:%Y%m}"),
            col("CRT_USR_ID", T.TEXT, lambda c: f"U{c.id % 7:03d}"),
        ),
    )
    products = TableSpec(
        name="PROD_MSTR",
        entities=lambda w: w.products,
        primary_key=("PROD_ID",),
        columns=(
            col("PROD_ID", T.INTEGER, lambda p: str(p.id), nullable=False),
            col("SKU_CD", T.TEXT, lambda p: p.sku),
            col("PROD_DESC", T.TEXT, lambda p: p.name),
            col("PROD_LONG_DESC", T.TEXT, lambda p: p.description),
            col("BRND_NM", T.TEXT, lambda p: p.brand),
            col("CAT_CD", T.TEXT, lambda p: CATEGORY_CODES[p.category]),
            col("UNIT_PRC_CENTS", T.INTEGER, lambda p: fmt.cents(p.price)),
            col("UNIT_CST_CENTS", T.INTEGER, lambda p: fmt.cents(p.cost)),
            col("WT_LB", T.DECIMAL, _lb),
            col("PROD_HT_IN", T.DECIMAL, lambda p: _inches(p.height_mm)),
            col("PROD_WD_IN", T.DECIMAL, lambda p: _inches(p.width_mm)),
            col("PROD_DP_IN", T.DECIMAL, lambda p: _inches(p.depth_mm)),
            col("ACTV_IND", T.TEXT, lambda p: fmt.flag(p.is_active, "Y", "N")),
            col("STK_QTY", T.INTEGER, lambda p: str(p.stock_qty)),
            col("REORDER_PT", T.INTEGER, lambda p: str(p.reorder_point)),
            col("CRT_DT", T.DATE, lambda p: fmt.iso_date(p.created_on)),
            col("SUPP_ID", T.INTEGER, lambda p: str(p.supplier_id)),
        ),
    )
    orders = TableSpec(
        name="ORD_HDR",
        entities=lambda w: w.orders,
        primary_key=("ORD_ID",),
        foreign_keys=(fk("CUST_ID", "CUST_MSTR", "CUST_ID"),),
        columns=(
            col("ORD_ID", T.INTEGER, lambda o: str(o.id), nullable=False),
            col("CUST_ID", T.INTEGER, lambda o: str(o.customer_id)),
            col("ORD_DT", T.TEXT, lambda o: fmt.strf(o.placed_at, "%Y%m%d")),
            col("ORD_TM", T.TEXT, lambda o: fmt.strf(o.placed_at, "%H%M")),
            col("ORD_STS_CD", T.TEXT, lambda o: STATUS_CODES[o.status]),
            col("CHNL_CD", T.TEXT, lambda o: CHANNEL_CODES[o.channel]),
            col("CRNCY_CD", T.TEXT, lambda o: "BRL"),
            col("SUB_TOT_AMT", T.DECIMAL, lambda o: fmt.money(o.subtotal)),
            col("SHP_FEE_AMT", T.DECIMAL, lambda o: fmt.money(o.shipping_fee)),
            col("DSCNT_AMT", T.DECIMAL, lambda o: fmt.money(o.discount)),
            col("TAX_AMT", T.DECIMAL, lambda o: fmt.money(o.tax)),
            col("ORD_TOT_AMT", T.DECIMAL, lambda o: fmt.money(o.total)),
            col("SHP_ADDR_TXT", T.TEXT, lambda o: _packed(o.ship_address)),
            col("BILL_ADDR_TXT", T.TEXT, lambda o: _packed(o.bill_address)),
            col("CPN_CD", T.TEXT, lambda o: o.coupon_code),
            col("ORD_NOTE_TXT", T.TEXT, lambda o: o.notes),
            col("GIFT_WRP_FLG", T.TEXT, lambda o: fmt.flag(o.is_gift, "Y", "N")),
            col("CNCL_RSN_CD", T.TEXT, lambda o: o.cancel_reason),
            col("SLS_REP_ID", T.INTEGER, lambda o: str(o.sales_rep_id)),
            col("ORD_SRC_IP", T.TEXT, lambda o: o.source_ip),
        ),
    )
    lines = TableSpec(
        name="ORD_LN",
        entities=lambda w: w.items,
        primary_key=("LN_ID",),
        foreign_keys=(fk("ORD_ID", "ORD_HDR", "ORD_ID"), fk("PROD_ID", "PROD_MSTR", "PROD_ID")),
        columns=(
            col("LN_ID", T.INTEGER, lambda i: str(i.id), nullable=False),
            col("ORD_ID", T.INTEGER, lambda i: str(i.order_id)),
            col("LN_NBR", T.INTEGER, lambda i: str(i.line_no)),
            col("PROD_ID", T.INTEGER, lambda i: str(i.product_id)),
            col("QTY", T.INTEGER, lambda i: str(i.quantity)),
            col("UNIT_PRC_AMT", T.DECIMAL, lambda i: fmt.money(i.unit_price)),
            col("LN_DSCNT_PCT", T.INTEGER, lambda i: str(i.discount_pct)),
            col("LN_TOT_AMT", T.DECIMAL, lambda i: fmt.money(i.line_total)),
            col("BKORD_FLG", T.TEXT, lambda i: fmt.flag(i.backorder, "Y", "N")),
            col("WHSE_CD", T.TEXT, lambda i: i.warehouse),
        ),
    )
    shipments = TableSpec(
        name="SHPMT",
        entities=lambda w: w.shipments,
        primary_key=("SHPMT_ID",),
        foreign_keys=(fk("ORD_ID", "ORD_HDR", "ORD_ID"),),
        columns=(
            col("SHPMT_ID", T.INTEGER, lambda s: str(s.id), nullable=False),
            col("ORD_ID", T.INTEGER, lambda s: str(s.order_id)),
            col("CARR_CD", T.TEXT, lambda s: CARRIER_CODES[s.carrier]),
            col("SVC_LVL_CD", T.TEXT, lambda s: SERVICE_CODES[s.service]),
            col("TRK_NBR", T.TEXT, lambda s: s.tracking_code),
            col("SHP_DT", T.TEXT, lambda s: fmt.strf(s.shipped_on, "%m/%d/%Y")),
            col("DLVR_DT", T.TEXT, lambda s: fmt.strf(s.delivered_on, "%m/%d/%Y")),
            col("EST_DLVR_DT", T.TEXT, lambda s: fmt.strf(s.estimated_on, "%m/%d/%Y")),
            col("PKG_WT_OZ", T.DECIMAL, lambda s: _oz(s.weight_g)),
            col("FRT_CST_CENTS", T.INTEGER, lambda s: fmt.cents(s.cost)),
            col("SIG_RQRD_FLG", T.TEXT, lambda s: fmt.flag(s.signature_required, "Y", "N")),
        ),
    )
    payments = TableSpec(
        name="PYMT",
        entities=lambda w: w.payments,
        primary_key=("PYMT_ID",),
        foreign_keys=(fk("ORD_ID", "ORD_HDR", "ORD_ID"),),
        columns=(
            col("PYMT_ID", T.INTEGER, lambda p: str(p.id), nullable=False),
            col("ORD_ID", T.INTEGER, lambda p: str(p.order_id)),
            col("PYMT_MTHD_CD", T.TEXT, lambda p: METHOD_CODES[p.method]),
            col("INSTLMT_CNT", T.INTEGER, lambda p: str(p.installments)),
            col("PYMT_AMT", T.DECIMAL, lambda p: fmt.money(p.amount)),
            col("PYMT_TS", T.TIMESTAMP, lambda p: fmt.strf(p.paid_at, "%Y-%m-%d %H:%M:%S")),
            col("PYMT_STS_CD", T.TEXT, lambda p: PAYMENT_STATUS_CODES[p.status]),
            col("CARD_LST4", T.TEXT, lambda p: p.card_last4),
            col("AUTH_CD", T.TEXT, lambda p: p.auth_code),
            col("GTWY_TXN_ID", T.TEXT, lambda p: p.gateway_ref),
        ),
    )
    audit = TableSpec(
        name="AUD_LOG",
        entities=lambda w: w.orders,
        primary_key=("AUD_ID",),
        columns=(
            col("AUD_ID", T.INTEGER, lambda o: str(o.id), nullable=False),
            col("TBL_NM", T.TEXT, lambda o: "ORD_HDR"),
            col("REC_ID", T.INTEGER, lambda o: str(o.id)),
            col("ACTN_CD", T.TEXT, lambda o: "I"),
            col("CHG_TS", T.TIMESTAMP, lambda o: fmt.strf(o.placed_at, "%Y-%m-%d %H:%M:%S")),
            col("USR_ID", T.TEXT, lambda o: f"U{o.sales_rep_id:03d}"),
        ),
    )
    return SystemSpec(
        system="loja_a",
        tables=(customers, products, orders, lines, shipments, payments, audit),
    )


def _target() -> SystemSpec:
    customers = TableSpec(
        name="customers",
        entities=lambda w: w.customers,
        primary_key=("id",),
        columns=(
            col("id", T.INTEGER, lambda c: str(c.id), nullable=False),
            col("full_name", T.TEXT, lambda c: f"{c.first_name} {c.last_name}"),
            col("email", T.TEXT, lambda c: c.email),
            col("phone", T.TEXT, lambda c: c.phone_area + c.phone_number),
            col("birth_date", T.DATE, lambda c: fmt.iso_date(c.birth_date)),
            col("document_number", T.TEXT, lambda c: c.cpf.replace(".", "").replace("-", "")),
            col("created_at", T.TIMESTAMP, lambda c: fmt.iso_ts(c.created_at)),
            col("address_street", T.TEXT, lambda c: _street_line(c.address)),
            col("address_complement", T.TEXT, lambda c: c.address.complement),
            col("address_district", T.TEXT, lambda c: c.address.district),
            col("address_city", T.TEXT, lambda c: c.address.city),
            col("address_state", T.TEXT, lambda c: c.address.state),
            col("address_zip", T.TEXT, lambda c: c.address.zip),
            col("is_active", T.BOOLEAN, lambda c: fmt.boolean(c.is_active), nullable=False),
            col("marketing_opt_in", T.BOOLEAN, lambda c: fmt.boolean(c.marketing_opt_in)),
            col("segment", T.TEXT, lambda c: c.segment),
            col("credit_limit", T.DECIMAL, lambda c: fmt.money(c.credit_limit)),
            col("preferred_language", T.TEXT, lambda c: LANGUAGE[c.preferred_language][1]),
            col("loyalty_points", T.INTEGER, lambda c: str(c.loyalty_points)),
            col("country_code", T.TEXT, lambda c: "BR", nullable=False),
        ),
    )
    products = TableSpec(
        name="products",
        entities=lambda w: w.products,
        primary_key=("id",),
        columns=(
            col("id", T.INTEGER, lambda p: str(p.id), nullable=False),
            col("sku", T.TEXT, lambda p: p.sku),
            col("name", T.TEXT, lambda p: p.name),
            col("description", T.TEXT, lambda p: p.description),
            col("brand", T.TEXT, lambda p: p.brand),
            col("category", T.TEXT, lambda p: p.category),
            col("price", T.DECIMAL, lambda p: fmt.money(p.price)),
            col("cost", T.DECIMAL, lambda p: fmt.money(p.cost)),
            col("weight_kg", T.DECIMAL, lambda p: fmt.rounded(Decimal(_lb(p)) * LB_TO_KG, 3)),
            col("height_cm", T.DECIMAL, lambda p: _cm(p.height_mm)),
            col("width_cm", T.DECIMAL, lambda p: _cm(p.width_mm)),
            col("depth_cm", T.DECIMAL, lambda p: _cm(p.depth_mm)),
            col("is_active", T.BOOLEAN, lambda p: fmt.boolean(p.is_active)),
            col("stock_quantity", T.INTEGER, lambda p: str(p.stock_qty)),
            col("created_on", T.DATE, lambda p: fmt.iso_date(p.created_on)),
        ),
    )
    orders = TableSpec(
        name="orders",
        entities=lambda w: w.orders,
        primary_key=("id",),
        foreign_keys=(fk("customer_id", "customers", "id"),),
        columns=(
            col("id", T.INTEGER, lambda o: str(o.id), nullable=False),
            col("customer_id", T.INTEGER, lambda o: str(o.customer_id), nullable=False),
            col("placed_at", T.TIMESTAMP, lambda o: fmt.iso_ts(o.placed_at)),
            col("status", T.TEXT, lambda o: o.status),
            col("channel", T.TEXT, lambda o: o.channel),
            col("currency", T.TEXT, lambda o: "BRL"),
            col("subtotal", T.DECIMAL, lambda o: fmt.money(o.subtotal)),
            col("shipping_fee", T.DECIMAL, lambda o: fmt.money(o.shipping_fee)),
            col("discount_amount", T.DECIMAL, lambda o: fmt.money(o.discount)),
            col("total", T.DECIMAL, lambda o: fmt.money(o.total)),
            col("ship_street", T.TEXT, lambda o: _street_line(o.ship_address)),
            col("ship_city", T.TEXT, lambda o: o.ship_address.city),
            col("ship_state", T.TEXT, lambda o: o.ship_address.state),
            col("ship_zip", T.TEXT, lambda o: o.ship_address.zip),
            col("coupon_code", T.TEXT, lambda o: o.coupon_code),
            col("notes", T.TEXT, lambda o: o.notes),
            col("is_gift", T.BOOLEAN, lambda o: fmt.boolean(o.is_gift)),
            col("source_system", T.TEXT, lambda o: "loja_a", nullable=False),
        ),
    )
    items = TableSpec(
        name="order_items",
        entities=lambda w: w.items,
        primary_key=("id",),
        foreign_keys=(fk("order_id", "orders", "id"), fk("product_id", "products", "id")),
        columns=(
            col("id", T.INTEGER, lambda i: str(i.id), nullable=False),
            col("order_id", T.INTEGER, lambda i: str(i.order_id), nullable=False),
            col("line_number", T.INTEGER, lambda i: str(i.line_no)),
            col("product_id", T.INTEGER, lambda i: str(i.product_id)),
            col("quantity", T.INTEGER, lambda i: str(i.quantity)),
            col("unit_price", T.DECIMAL, lambda i: fmt.money(i.unit_price)),
            col(
                "discount_rate", T.DECIMAL, lambda i: fmt.rounded(Decimal(i.discount_pct) / 100, 2)
            ),
            col("line_total", T.DECIMAL, lambda i: fmt.money(i.line_total)),
        ),
    )
    shipments = TableSpec(
        name="shipments",
        entities=lambda w: w.shipments,
        primary_key=("id",),
        foreign_keys=(fk("order_id", "orders", "id"),),
        columns=(
            col("id", T.INTEGER, lambda s: str(s.id), nullable=False),
            col("order_id", T.INTEGER, lambda s: str(s.order_id), nullable=False),
            col("carrier", T.TEXT, lambda s: s.carrier),
            col("service_level", T.TEXT, lambda s: s.service),
            col("tracking_code", T.TEXT, lambda s: s.tracking_code),
            col("shipped_on", T.DATE, lambda s: fmt.iso_date(s.shipped_on)),
            col("delivered_on", T.DATE, lambda s: fmt.iso_date(s.delivered_on)),
            col(
                "package_weight_kg",
                T.DECIMAL,
                lambda s: fmt.rounded(Decimal(_oz(s.weight_g)) * OZ_TO_KG, 3),
            ),
            col("freight_cost", T.DECIMAL, lambda s: fmt.money(s.cost)),
        ),
    )
    payments = TableSpec(
        name="payments",
        entities=lambda w: w.payments,
        primary_key=("id",),
        foreign_keys=(fk("order_id", "orders", "id"),),
        columns=(
            col("id", T.INTEGER, lambda p: str(p.id), nullable=False),
            col("order_id", T.INTEGER, lambda p: str(p.order_id), nullable=False),
            col("method", T.TEXT, lambda p: p.method),
            col("installments", T.INTEGER, lambda p: str(p.installments)),
            col("amount", T.DECIMAL, lambda p: fmt.money(p.amount)),
            col("paid_at", T.TIMESTAMP, lambda p: fmt.iso_ts(p.paid_at)),
            col("status", T.TEXT, lambda p: p.status),
            col("transaction_reference", T.TEXT, lambda p: p.gateway_ref),
        ),
    )
    return SystemSpec(
        system="plataforma_x",
        tables=(customers, products, orders, items, shipments, payments),
    )


def _cm(mm: int) -> str:
    return fmt.rounded(Decimal(_inches(mm)) * IN_TO_CM, 1)


PAIR = PairSpec(
    name="loja_a__plataforma_x",
    split="dev",
    seed=20241001,
    source=_source(),
    target=_target(),
    sizes={"customers": 60, "products": 30, "orders": 150},
)

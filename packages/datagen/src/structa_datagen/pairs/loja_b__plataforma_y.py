"""Test pair. Frozen by datasets/test.lock (ADR 0003): never tune against it.

Source ``loja_b``: Brazilian legacy system with Portuguese abbreviated names
(NM_CLI, VL_TOT_PED), "Last, First" names, split phone and street fields,
grams and millimetres, S/N flags, packed fields with ';', '|', '.' and 'x'.

Target ``plataforma_y``: English schema with its own vocabulary (accounts,
purchases, catalog items, deliveries).
"""

from __future__ import annotations

from decimal import Decimal

from structa_core.schema import ColumnType as T
from structa_datagen import fmt
from structa_datagen.spec import PairSpec, SystemSpec, TableSpec, col, fk
from structa_datagen.world import Address, Product

CATEGORY_CODES = {
    "electronics": "10",
    "home": "20",
    "sports": "30",
    "books": "40",
    "toys": "50",
    "beauty": "60",
}
TIER_CODES = {"retail": "V", "wholesale": "A", "vip": "P"}
STATUS_CODES = {
    "pending": "AB",
    "paid": "PG",
    "shipped": "EN",
    "delivered": "ET",
    "cancelled": "CA",
}
CHANNEL_CODES = {"web": "SITE", "app": "APP", "store": "LOJA"}
CANCEL_CODES = {"stock": "ESTOQUE", "customer": "CLIENTE", "fraud": "FRAUDE"}
CARRIER_NAMES = {
    "correios": "Correios",
    "jadlog": "Jadlog",
    "loggi": "Loggi",
    "azul_cargo": "Azul Cargo",
}
SERVICE_NAMES = {"standard": "Normal", "express": "Expressa"}
METHOD_CODES = {"credit_card": "CRED", "debit_card": "DEB", "pix": "PIX", "boleto": "BOL"}
PAYMENT_STATUS = {"approved": "APROV", "refused": "RECUS", "refunded": "ESTOR"}
LANGUAGE = {"pt": ("POR", "pt-BR"), "en": ("ING", "en-US")}
GENDER = {"F": "F", "M": "M", "X": "N"}


def _sn(value: bool) -> str:
    return fmt.flag(value, "S", "N")


def _street(a: Address) -> str:
    return f"{a.street}, {a.number}"


def _delivery(a: Address) -> str:
    return f"{_street(a)};{a.city};{a.state};{a.zip}"


def _tenth(mm: int) -> str:
    return fmt.rounded(Decimal(mm) / 10, 1)


def _kg(grams: int) -> str:
    return fmt.rounded(Decimal(grams) / 1000, 3)


def _dimensions(p: Product) -> str:
    return f"{p.height_mm}x{p.width_mm}x{p.depth_mm}"


def _source() -> SystemSpec:
    clientes = TableSpec(
        name="CLIENTES",
        entities=lambda w: w.customers,
        primary_key=("CD_CLI",),
        columns=(
            col("CD_CLI", T.INTEGER, lambda c: str(c.id), nullable=False),
            col("NM_CLI", T.TEXT, lambda c: f"{c.last_name}, {c.first_name}"),
            col("NM_MAE", T.TEXT, lambda c: c.mother_name),
            col("DS_EMAIL", T.TEXT, lambda c: c.email),
            col("NR_TEL_DDD", T.TEXT, lambda c: c.phone_area),
            col("NR_TEL", T.TEXT, lambda c: c.phone_number),
            col("DT_NASC", T.TEXT, lambda c: fmt.strf(c.birth_date, "%d/%m/%Y")),
            col("NR_CPF", T.TEXT, lambda c: c.cpf),
            col("NR_RG", T.TEXT, lambda c: c.rg),
            col("CD_SEXO", T.TEXT, lambda c: GENDER[c.gender]),
            col("DT_CAD", T.TEXT, lambda c: fmt.strf(c.created_at, "%d/%m/%Y %H:%M:%S")),
            col("DT_ULT_ALT", T.TEXT, lambda c: fmt.strf(c.updated_at, "%d/%m/%Y")),
            col("DS_LOGRADOURO", T.TEXT, lambda c: c.address.street),
            col("NR_ENDERECO", T.TEXT, lambda c: c.address.number),
            col("DS_COMPLEMENTO", T.TEXT, lambda c: c.address.complement),
            col("DS_BAIRRO", T.TEXT, lambda c: c.address.district),
            col("NM_CIDADE", T.TEXT, lambda c: c.address.city),
            col("SG_UF", T.TEXT, lambda c: c.address.state),
            col("NR_CEP", T.TEXT, lambda c: c.address.zip),
            col("FL_ATIVO", T.TEXT, lambda c: _sn(c.is_active)),
            col("FL_ACEITA_EMAIL", T.TEXT, lambda c: _sn(c.marketing_opt_in)),
            col("TP_CLIENTE", T.TEXT, lambda c: TIER_CODES[c.segment]),
            col("VL_LIMITE_CENT", T.INTEGER, lambda c: fmt.cents(c.credit_limit)),
            col("QT_PONTOS", T.INTEGER, lambda c: str(c.loyalty_points)),
            col("CD_IDIOMA", T.TEXT, lambda c: LANGUAGE[c.preferred_language][0]),
            col("CD_USU_CAD", T.TEXT, lambda c: f"USR{c.id % 5:02d}"),
            col("FL_EXCLUIDO", T.TEXT, lambda c: "N"),
            col("DS_OBS", T.TEXT, lambda c: "Cliente antigo" if c.id % 9 == 0 else None),
        ),
    )
    produtos = TableSpec(
        name="PRODUTOS",
        entities=lambda w: w.products,
        primary_key=("CD_PROD",),
        columns=(
            col("CD_PROD", T.INTEGER, lambda p: str(p.id), nullable=False),
            col("CD_REF", T.TEXT, lambda p: p.sku),
            col("DS_PROD", T.TEXT, lambda p: p.name),
            col("DS_DETALHADA", T.TEXT, lambda p: p.description),
            col("NM_MARCA", T.TEXT, lambda p: p.brand),
            col(
                "CD_CATEG_SUB",
                T.TEXT,
                lambda p: f"{CATEGORY_CODES[p.category]}.{p.subcategory}",
            ),
            col("VL_VENDA", T.DECIMAL, lambda p: fmt.money(p.price)),
            col("VL_CUSTO", T.DECIMAL, lambda p: fmt.money(p.cost)),
            col("PS_BRUTO_G", T.INTEGER, lambda p: str(p.weight_g)),
            col("DS_DIMENSOES", T.TEXT, _dimensions),
            col("FL_ATIVO", T.TEXT, lambda p: _sn(p.is_active)),
            col("QT_ESTOQUE", T.INTEGER, lambda p: str(p.stock_qty)),
            col("QT_EST_MIN", T.INTEGER, lambda p: str(p.reorder_point)),
            col("DT_CAD_PROD", T.TEXT, lambda p: fmt.strf(p.created_on, "%d/%m/%Y")),
            col("CD_FORNEC", T.INTEGER, lambda p: str(p.supplier_id)),
            col("CD_NCM", T.TEXT, lambda p: p.ncm),
            col("PC_ICMS", T.DECIMAL, lambda p: fmt.money(p.icms_rate * 100)),
        ),
    )
    pedidos = TableSpec(
        name="PEDIDOS",
        entities=lambda w: w.orders,
        primary_key=("NR_PED",),
        foreign_keys=(fk("CD_CLI", "CLIENTES", "CD_CLI"),),
        columns=(
            col("NR_PED", T.INTEGER, lambda o: str(o.id), nullable=False),
            col("CD_CLI", T.INTEGER, lambda o: str(o.customer_id)),
            col("DT_PED", T.TEXT, lambda o: fmt.strf(o.placed_at, "%d/%m/%Y %H:%M")),
            col("ST_PED", T.TEXT, lambda o: STATUS_CODES[o.status]),
            col("CD_CANAL", T.TEXT, lambda o: CHANNEL_CODES[o.channel]),
            col("VL_MERC", T.DECIMAL, lambda o: fmt.money(o.subtotal)),
            col("VL_FRETE", T.DECIMAL, lambda o: fmt.money(o.shipping_fee)),
            col("VL_DESC", T.DECIMAL, lambda o: fmt.money(o.discount)),
            col("VL_IMPOSTO", T.DECIMAL, lambda o: fmt.money(o.tax)),
            col("VL_TOTAL", T.DECIMAL, lambda o: fmt.money(o.total)),
            col("DS_END_ENTREGA", T.TEXT, lambda o: _delivery(o.ship_address)),
            col("DS_END_COBRANCA", T.TEXT, lambda o: _delivery(o.bill_address)),
            col("CD_CUPOM", T.TEXT, lambda o: o.coupon_code),
            col("DS_OBS_PED", T.TEXT, lambda o: o.notes),
            col("FL_PRESENTE", T.TEXT, lambda o: _sn(o.is_gift)),
            col(
                "DS_MOTIVO_CANC",
                T.TEXT,
                lambda o: CANCEL_CODES[o.cancel_reason] if o.cancel_reason else None,
            ),
            col("NR_NF", T.TEXT, lambda o: o.invoice_number),
            col("CD_VENDEDOR", T.INTEGER, lambda o: str(o.sales_rep_id)),
        ),
    )
    itens = TableSpec(
        name="ITENS_PEDIDO",
        entities=lambda w: w.items,
        primary_key=("ID_ITEM",),
        foreign_keys=(fk("NR_PED", "PEDIDOS", "NR_PED"), fk("CD_PROD", "PRODUTOS", "CD_PROD")),
        columns=(
            col("ID_ITEM", T.INTEGER, lambda i: str(i.id), nullable=False),
            col("NR_PED", T.INTEGER, lambda i: str(i.order_id)),
            col("NR_ITEM", T.INTEGER, lambda i: str(i.line_no)),
            col("CD_PROD", T.INTEGER, lambda i: str(i.product_id)),
            col("QT_ITEM", T.INTEGER, lambda i: str(i.quantity)),
            col("VL_UNIT_CENT", T.INTEGER, lambda i: fmt.cents(i.unit_price)),
            col("PC_DESC", T.INTEGER, lambda i: str(i.discount_pct)),
            col("VL_TOT_ITEM", T.DECIMAL, lambda i: fmt.money(i.line_total)),
            col("CD_DEPOSITO", T.TEXT, lambda i: i.warehouse),
            col("FL_ENCOMENDA", T.TEXT, lambda i: _sn(i.backorder)),
        ),
    )
    entregas = TableSpec(
        name="ENTREGAS",
        entities=lambda w: w.shipments,
        primary_key=("CD_ENTREGA",),
        foreign_keys=(fk("NR_PED", "PEDIDOS", "NR_PED"),),
        columns=(
            col("CD_ENTREGA", T.INTEGER, lambda s: str(s.id), nullable=False),
            col("NR_PED", T.INTEGER, lambda s: str(s.order_id)),
            col(
                "DS_TRANSP_SERV",
                T.TEXT,
                lambda s: f"{CARRIER_NAMES[s.carrier]}|{SERVICE_NAMES[s.service]}",
            ),
            col("CD_RASTREIO", T.TEXT, lambda s: s.tracking_code),
            col("DT_ENVIO", T.TEXT, lambda s: fmt.strf(s.shipped_on, "%d/%m/%Y")),
            col("DT_ENTREGA", T.TEXT, lambda s: fmt.strf(s.delivered_on, "%d/%m/%Y")),
            col("DT_PREV_ENTREGA", T.TEXT, lambda s: fmt.strf(s.estimated_on, "%d/%m/%Y")),
            col("PS_PACOTE_G", T.INTEGER, lambda s: str(s.weight_g)),
            col("VL_FRETE_CENT", T.INTEGER, lambda s: fmt.cents(s.cost)),
            col("FL_ASSINATURA", T.TEXT, lambda s: _sn(s.signature_required)),
        ),
    )
    pagamentos = TableSpec(
        name="PAGAMENTOS",
        entities=lambda w: w.payments,
        primary_key=("CD_PAGTO",),
        foreign_keys=(fk("NR_PED", "PEDIDOS", "NR_PED"),),
        columns=(
            col("CD_PAGTO", T.INTEGER, lambda p: str(p.id), nullable=False),
            col("NR_PED", T.INTEGER, lambda p: str(p.order_id)),
            col("TP_PAGTO", T.TEXT, lambda p: METHOD_CODES[p.method]),
            col("QT_PARCELAS", T.INTEGER, lambda p: str(p.installments)),
            col("VL_PAGO_CENT", T.INTEGER, lambda p: fmt.cents(p.amount)),
            col("DT_PAGTO", T.TEXT, lambda p: fmt.strf(p.paid_at, "%Y%m%d")),
            col("HR_PAGTO", T.TEXT, lambda p: fmt.strf(p.paid_at, "%H%M%S")),
            col("ST_PAGTO", T.TEXT, lambda p: PAYMENT_STATUS[p.status]),
            col("NR_AUTORIZ", T.TEXT, lambda p: p.auth_code),
            col(
                "NR_CARTAO_MASC",
                T.TEXT,
                lambda p: f"**** {p.card_last4}" if p.card_last4 else None,
            ),
            col("CD_TRANSACAO", T.TEXT, lambda p: p.gateway_ref),
        ),
    )
    return SystemSpec(
        system="loja_b",
        tables=(clientes, produtos, pedidos, itens, entregas, pagamentos),
    )


def _target() -> SystemSpec:
    accounts = TableSpec(
        name="accounts",
        entities=lambda w: w.customers,
        primary_key=("account_id",),
        columns=(
            col("account_id", T.INTEGER, lambda c: str(c.id), nullable=False),
            col("first_name", T.TEXT, lambda c: c.first_name),
            col("last_name", T.TEXT, lambda c: c.last_name),
            col("email", T.TEXT, lambda c: c.email),
            col("phone", T.TEXT, lambda c: c.phone_area + c.phone_number),
            col("birth_date", T.DATE, lambda c: fmt.iso_date(c.birth_date)),
            col("tax_id", T.TEXT, lambda c: c.cpf),
            col("signup_at", T.TIMESTAMP, lambda c: fmt.iso_ts(c.created_at)),
            col("street_address", T.TEXT, lambda c: _street(c.address)),
            col("address_line2", T.TEXT, lambda c: c.address.complement),
            col("district", T.TEXT, lambda c: c.address.district),
            col("city", T.TEXT, lambda c: c.address.city),
            col("state_code", T.TEXT, lambda c: c.address.state),
            col("postal_code", T.TEXT, lambda c: c.address.zip),
            col("active", T.BOOLEAN, lambda c: fmt.boolean(c.is_active), nullable=False),
            col("email_opt_in", T.BOOLEAN, lambda c: fmt.boolean(c.marketing_opt_in)),
            col("tier", T.TEXT, lambda c: c.segment),
            col("credit_limit", T.DECIMAL, lambda c: fmt.money(c.credit_limit)),
            col("loyalty_points", T.INTEGER, lambda c: str(c.loyalty_points)),
            col("locale", T.TEXT, lambda c: LANGUAGE[c.preferred_language][1]),
            col("country", T.TEXT, lambda c: "BR", nullable=False),
        ),
    )
    catalog = TableSpec(
        name="catalog_items",
        entities=lambda w: w.products,
        primary_key=("item_id",),
        columns=(
            col("item_id", T.INTEGER, lambda p: str(p.id), nullable=False),
            col("sku", T.TEXT, lambda p: p.sku),
            col("title", T.TEXT, lambda p: p.name),
            col("long_description", T.TEXT, lambda p: p.description),
            col("brand", T.TEXT, lambda p: p.brand),
            col("category", T.TEXT, lambda p: p.category),
            col("subcategory", T.INTEGER, lambda p: str(p.subcategory)),
            col("list_price", T.DECIMAL, lambda p: fmt.money(p.price)),
            col("unit_cost", T.DECIMAL, lambda p: fmt.money(p.cost)),
            col("weight_kg", T.DECIMAL, lambda p: _kg(p.weight_g)),
            col("height_cm", T.DECIMAL, lambda p: _tenth(p.height_mm)),
            col("width_cm", T.DECIMAL, lambda p: _tenth(p.width_mm)),
            col("depth_cm", T.DECIMAL, lambda p: _tenth(p.depth_mm)),
            col("enabled", T.BOOLEAN, lambda p: fmt.boolean(p.is_active)),
            col("stock_on_hand", T.INTEGER, lambda p: str(p.stock_qty)),
            col("listed_on", T.DATE, lambda p: fmt.iso_date(p.created_on)),
        ),
    )
    purchases = TableSpec(
        name="purchases",
        entities=lambda w: w.orders,
        primary_key=("purchase_id",),
        foreign_keys=(fk("account_id", "accounts", "account_id"),),
        columns=(
            col("purchase_id", T.INTEGER, lambda o: str(o.id), nullable=False),
            col("account_id", T.INTEGER, lambda o: str(o.customer_id), nullable=False),
            col("ordered_at", T.TIMESTAMP, lambda o: fmt.iso_ts(o.placed_at)),
            col("state", T.TEXT, lambda o: o.status),
            col("sales_channel", T.TEXT, lambda o: o.channel),
            col("items_total", T.DECIMAL, lambda o: fmt.money(o.subtotal)),
            col("freight_amount", T.DECIMAL, lambda o: fmt.money(o.shipping_fee)),
            col("discount_amount", T.DECIMAL, lambda o: fmt.money(o.discount)),
            col("grand_total", T.DECIMAL, lambda o: fmt.money(o.total)),
            col("currency_code", T.TEXT, lambda o: "BRL", nullable=False),
            col("delivery_line1", T.TEXT, lambda o: _street(o.ship_address)),
            col("delivery_city", T.TEXT, lambda o: o.ship_address.city),
            col("delivery_state", T.TEXT, lambda o: o.ship_address.state),
            col("delivery_postcode", T.TEXT, lambda o: o.ship_address.zip),
            col("promo_code", T.TEXT, lambda o: o.coupon_code),
            col("customer_note", T.TEXT, lambda o: o.notes),
            col("gift", T.BOOLEAN, lambda o: fmt.boolean(o.is_gift)),
            col("cancellation_reason", T.TEXT, lambda o: o.cancel_reason),
            col("origin", T.TEXT, lambda o: "loja_b", nullable=False),
        ),
    )
    lines = TableSpec(
        name="purchase_lines",
        entities=lambda w: w.items,
        primary_key=("line_id",),
        foreign_keys=(
            fk("purchase_id", "purchases", "purchase_id"),
            fk("item_id", "catalog_items", "item_id"),
        ),
        columns=(
            col("line_id", T.INTEGER, lambda i: str(i.id), nullable=False),
            col("purchase_id", T.INTEGER, lambda i: str(i.order_id), nullable=False),
            col("position", T.INTEGER, lambda i: str(i.line_no)),
            col("item_id", T.INTEGER, lambda i: str(i.product_id)),
            col("qty", T.INTEGER, lambda i: str(i.quantity)),
            col("unit_price", T.DECIMAL, lambda i: fmt.money(i.unit_price)),
            col(
                "discount_ratio",
                T.DECIMAL,
                lambda i: fmt.rounded(Decimal(i.discount_pct) / 100, 2),
            ),
            col("amount", T.DECIMAL, lambda i: fmt.money(i.line_total)),
        ),
    )
    deliveries = TableSpec(
        name="deliveries",
        entities=lambda w: w.shipments,
        primary_key=("delivery_id",),
        foreign_keys=(fk("purchase_id", "purchases", "purchase_id"),),
        columns=(
            col("delivery_id", T.INTEGER, lambda s: str(s.id), nullable=False),
            col("purchase_id", T.INTEGER, lambda s: str(s.order_id), nullable=False),
            col("carrier", T.TEXT, lambda s: s.carrier),
            col("service_level", T.TEXT, lambda s: s.service),
            col("tracking_number", T.TEXT, lambda s: s.tracking_code),
            col("dispatched_on", T.DATE, lambda s: fmt.iso_date(s.shipped_on)),
            col("delivered_on", T.DATE, lambda s: fmt.iso_date(s.delivered_on)),
            col("parcel_weight_kg", T.DECIMAL, lambda s: _kg(s.weight_g)),
            col("shipping_cost", T.DECIMAL, lambda s: fmt.money(s.cost)),
        ),
    )
    payments = TableSpec(
        name="payments",
        entities=lambda w: w.payments,
        primary_key=("payment_id",),
        foreign_keys=(fk("purchase_id", "purchases", "purchase_id"),),
        columns=(
            col("payment_id", T.INTEGER, lambda p: str(p.id), nullable=False),
            col("purchase_id", T.INTEGER, lambda p: str(p.order_id), nullable=False),
            col("method", T.TEXT, lambda p: p.method),
            col("installments", T.INTEGER, lambda p: str(p.installments)),
            col("amount_paid", T.DECIMAL, lambda p: fmt.money(p.amount)),
            col("paid_at", T.TIMESTAMP, lambda p: fmt.iso_ts(p.paid_at)),
            col("status", T.TEXT, lambda p: p.status),
            col("gateway_reference", T.TEXT, lambda p: p.gateway_ref),
        ),
    )
    return SystemSpec(
        system="plataforma_y",
        tables=(accounts, catalog, purchases, lines, deliveries, payments),
    )


PAIR = PairSpec(
    name="loja_b__plataforma_y",
    split="test",
    seed=20241115,
    source=_source(),
    target=_target(),
    sizes={"customers": 50, "products": 25, "orders": 120},
)

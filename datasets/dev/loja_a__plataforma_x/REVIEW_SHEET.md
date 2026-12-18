# Ficha de revisão: loja_a__plataforma_x (dev)

Gerada por `structa-datagen review`. Marque **OK** ou descreva a correção na última coluna e registre a revisão em `datasets/REVIEW.md`.

Resumo: 101 source columns | categories: direct 44, merge 4, no_match 26, split 1, transform 26 | difficulty: easy 38, hard 14, medium 49 | tags: abbreviation 33, codes 13, date_format 6, decoy 9, internal 5, no_table 6, packed 2, pii 2, redundant 2, synonym 5, units 9

| # | Origem | Amostras | Destino (transformações) | Categoria | Dificuldade | Etiquetas | Nota | Revisão |
|---|---|---|---|---|---|---|---|---|
| 1 | `CUST_MSTR.CUST_ID` | `1` · `2` · `3` | `customers.id` (identity) | direct | easy |  |  |  |
| 2 | `CUST_MSTR.CUST_FST_NM` | `Benício` · `João Guilherme` · `Kevin` | `customers.full_name` (concat) | merge | medium | abbreviation |  |  |
| 3 | `CUST_MSTR.CUST_LST_NM` | `Rocha` · `Pires` · `Moreira` | `customers.full_name` (concat) | merge | medium | abbreviation |  |  |
| 4 | `CUST_MSTR.CUST_NM_UPPR` | `BENÍCIO ROCHA` · `JOÃO GUILHERME PIRES` · `KEVIN MOREIRA` | (sem par) | no_match | hard | decoy, redundant | Uppercase copy of the name; full_name comes from first and last name. |  |
| 5 | `CUST_MSTR.CUST_EMAIL_ADDR` | `camargoalexia1@example.com` · `nogueiramanuela2@example.com` · `laisda-mata3@example.com` | `customers.email` (identity) | direct | easy |  |  |  |
| 6 | `CUST_MSTR.PHN_NBR` | `15911848995` · `23932544743` · `94960585674` | `customers.phone` (identity) | direct | medium | abbreviation |  |  |
| 7 | `CUST_MSTR.FAX_NBR` | (vazio) | (sem par) | no_match | easy |  | Always empty. |  |
| 8 | `CUST_MSTR.BRTH_DT` | `22/06/1993` · `02/10/1986` · `01/09/2000` | `customers.birth_date` (parse_date) | transform | medium | abbreviation, date_format |  |  |
| 9 | `CUST_MSTR.CUST_AGE_YRS` | `31` · `38` · `24` | (sem par) | no_match | medium | redundant | Derived from the birth date. |  |
| 10 | `CUST_MSTR.GNDR_CD` | `F` · `M` · `X` | (sem par) | no_match | easy |  | Not kept by the target. |  |
| 11 | `CUST_MSTR.TAX_ID` | `65943826165` · `82154213855` · `30937780421` | `customers.document_number` (identity) | direct | hard | synonym | TAX_ID holds the CPF, the Brazilian personal tax number. |  |
| 12 | `CUST_MSTR.CRT_TS` | `20230427121129` · `20211121095644` · `20210927162424` | `customers.created_at` (parse_date) | transform | medium | abbreviation, date_format |  |  |
| 13 | `CUST_MSTR.ADDR_LN1` | `Passarela Arthur Miguel Sá, 2586` · `Estrada de Jesus, 1940` · `Lagoa Davi Lucas Costa, 3796` | `customers.address_street` (identity) | direct | medium | abbreviation |  |  |
| 14 | `CUST_MSTR.ADDR_LN2` | `Apto 174` · `Apto 90` · `Apto 189` | `customers.address_complement` (identity) | direct | medium | abbreviation |  |  |
| 15 | `CUST_MSTR.NBRHD_NM` | `Colégio Batista` · `Coqueiros` · `Nova America` | `customers.address_district` (identity) | direct | hard | abbreviation, synonym |  |  |
| 16 | `CUST_MSTR.ADDR_CITY` | `Cassiano do Amparo` · `Costela` · `Araújo da Praia` | `customers.address_city` (identity) | direct | easy |  |  |  |
| 17 | `CUST_MSTR.ADDR_ST` | `SE` · `MG` · `PE` | `customers.address_state` (identity) | direct | medium | abbreviation, decoy | ST is state, not street or status. |  |
| 18 | `CUST_MSTR.ADDR_ZIP_CD` | `46025-272` · `00654-600` · `17020-940` | `customers.address_zip` (identity) | direct | easy |  |  |  |
| 19 | `CUST_MSTR.ACTV_FLG` | `Y` · `N` | `customers.is_active` (map_values) | transform | medium | codes |  |  |
| 20 | `CUST_MSTR.MKT_OPT_IN` | `N` · `Y` | `customers.marketing_opt_in` (map_values) | transform | medium | codes |  |  |
| 21 | `CUST_MSTR.CUST_SEG_CD` | `R` · `W` · `V` | `customers.segment` (map_values) | transform | medium | codes |  |  |
| 22 | `CUST_MSTR.CR_LMT_AMT` | `2200.00` · `9000.00` · `8900.00` | `customers.credit_limit` (identity) | direct | medium | abbreviation |  |  |
| 23 | `CUST_MSTR.PREF_LANG_CD` | `PT` · `EN` | `customers.preferred_language` (map_values) | transform | medium | codes |  |  |
| 24 | `CUST_MSTR.LYLTY_PTS` | `875` · `1621` · `4065` | `customers.loyalty_points` (identity) | direct | medium | abbreviation |  |  |
| 25 | `CUST_MSTR.REC_STS_CD` | `A` | (sem par) | no_match | medium | internal |  |  |
| 26 | `CUST_MSTR.BATCH_ID` | `B202304` · `B202111` · `B202109` | (sem par) | no_match | easy | internal |  |  |
| 27 | `CUST_MSTR.CRT_USR_ID` | `U001` · `U002` · `U003` | (sem par) | no_match | medium | internal |  |  |
| 28 | `PROD_MSTR.PROD_ID` | `1` · `2` · `3` | `products.id` (identity) | direct | easy |  |  |  |
| 29 | `PROD_MSTR.SKU_CD` | `SKU-00001` · `SKU-00002` · `SKU-00003` | `products.sku` (identity) | direct | easy |  |  |  |
| 30 | `PROD_MSTR.PROD_DESC` | `Aliquam Basic` · `Atque Max` · `Repellendus Basic` | `products.name` (identity) | direct | hard | decoy, synonym | PROD_DESC is the short product name; the long text is PROD_LONG_DESC. |  |
| 31 | `PROD_MSTR.PROD_LONG_DESC` | `Dolore earum quod hic repellat quod dolorem temporibus minus tenetur repudiandae.` · `Nisi architecto accusamus accusamus eaque in ratione delectus veniam.` · `Tempora dolore fugiat velit quas iste deserunt.` | `products.description` (identity) | direct | medium |  |  |  |
| 32 | `PROD_MSTR.BRND_NM` | `Fernandes Brasil` · `Castro Co` · `Vieira Co` | `products.brand` (identity) | direct | easy | abbreviation |  |  |
| 33 | `PROD_MSTR.CAT_CD` | `TOY` · `ELE` · `BTY` | `products.category` (map_values) | transform | medium | codes |  |  |
| 34 | `PROD_MSTR.UNIT_PRC_CENTS` | `62643` · `144952` · `220527` | `products.price` (scale) | transform | medium | units |  |  |
| 35 | `PROD_MSTR.UNIT_CST_CENTS` | `38251` · `84300` · `175182` | `products.cost` (scale) | transform | medium | abbreviation, units |  |  |
| 36 | `PROD_MSTR.WT_LB` | `24.3986` · `0.8267` · `33.7043` | `products.weight_kg` (scale) | transform | medium | units |  |  |
| 37 | `PROD_MSTR.PROD_HT_IN` | `38.70` · `10.35` · `46.42` | `products.height_cm` (scale) | transform | medium | abbreviation, units |  |  |
| 38 | `PROD_MSTR.PROD_WD_IN` | `24.69` · `19.80` · `21.73` | `products.width_cm` (scale) | transform | medium | abbreviation, units |  |  |
| 39 | `PROD_MSTR.PROD_DP_IN` | `6.73` · `19.37` · `19.65` | `products.depth_cm` (scale) | transform | hard | abbreviation, units |  |  |
| 40 | `PROD_MSTR.ACTV_IND` | `Y` · `N` | `products.is_active` (map_values) | transform | medium | codes |  |  |
| 41 | `PROD_MSTR.STK_QTY` | `24` · `544` · `231` | `products.stock_quantity` (identity) | direct | medium | abbreviation |  |  |
| 42 | `PROD_MSTR.REORDER_PT` | `16` · `50` · `47` | (sem par) | no_match | easy |  | Inventory planning stays in the ERP. |  |
| 43 | `PROD_MSTR.CRT_DT` | `2017-07-19` · `2018-06-15` · `2018-03-18` | `products.created_on` (identity) | direct | medium | abbreviation |  |  |
| 44 | `PROD_MSTR.SUPP_ID` | `108` · `137` · `116` | (sem par) | no_match | easy |  | Suppliers are not migrated. |  |
| 45 | `ORD_HDR.ORD_ID` | `1` · `2` · `3` | `orders.id` (identity) | direct | easy |  |  |  |
| 46 | `ORD_HDR.CUST_ID` | `18` · `25` · `44` | `orders.customer_id` (identity) | direct | easy |  |  |  |
| 47 | `ORD_HDR.ORD_DT` | `20210823` · `20220316` · `20200714` | `orders.placed_at` (concat, parse_date) | merge | hard | date_format |  |  |
| 48 | `ORD_HDR.ORD_TM` | `2340` · `1404` · `0810` | `orders.placed_at` (concat, parse_date) | merge | hard | date_format |  |  |
| 49 | `ORD_HDR.ORD_STS_CD` | `A` · `D` · `S` | `orders.status` (map_values) | transform | medium | codes |  |  |
| 50 | `ORD_HDR.CHNL_CD` | `W` · `S` · `M` | `orders.channel` (map_values) | transform | medium | codes |  |  |
| 51 | `ORD_HDR.CRNCY_CD` | `BRL` | `orders.currency` (identity) | direct | easy | abbreviation |  |  |
| 52 | `ORD_HDR.SUB_TOT_AMT` | `11238.49` · `21721.25` · `58.95` | `orders.subtotal` (identity) | direct | medium | abbreviation |  |  |
| 53 | `ORD_HDR.SHP_FEE_AMT` | `0.00` · `19.90` · `29.90` | `orders.shipping_fee` (identity) | direct | medium | abbreviation |  |  |
| 54 | `ORD_HDR.DSCNT_AMT` | `1123.85` · `0.00` · `1524.25` | `orders.discount_amount` (identity) | direct | medium | abbreviation |  |  |
| 55 | `ORD_HDR.TAX_AMT` | `1011.46` · `1954.91` · `5.31` | (sem par) | no_match | medium | decoy | The target does not store tax. |  |
| 56 | `ORD_HDR.ORD_TOT_AMT` | `10114.64` · `21721.25` · `58.95` | `orders.total` (identity) | direct | easy |  |  |  |
| 57 | `ORD_HDR.SHP_ADDR_TXT` | `Núcleo Pietra Monteiro, 3887\|Cassiano\|MS\|16342-278` · `Via Pastor, 553\|Silveira\|RN\|78638-136` · `Viela Cunha, 2769\|Jesus da Prata\|AP\|99037-651` | `orders.ship_street` (split)<br>`orders.ship_city` (split)<br>`orders.ship_state` (split)<br>`orders.ship_zip` (split) | split | hard | packed |  |  |
| 58 | `ORD_HDR.BILL_ADDR_TXT` | `Núcleo Pietra Monteiro, 3887\|Cassiano\|MS\|16342-278` · `Via Pastor, 553\|Silveira\|RN\|78638-136` · `Morro Pietro Pimenta, 474\|Ribeiro\|MG\|72875-589` | (sem par) | no_match | hard | decoy, packed | Billing address; the target keeps only the shipping address. |  |
| 59 | `ORD_HDR.CPN_CD` | `PROMO90` · `PROMO77` · `PROMO24` | `orders.coupon_code` (identity) | direct | medium | abbreviation |  |  |
| 60 | `ORD_HDR.ORD_NOTE_TXT` | `Ligar antes` · `Deixar na portaria` | `orders.notes` (identity) | direct | easy |  |  |  |
| 61 | `ORD_HDR.GIFT_WRP_FLG` | `N` · `Y` | `orders.is_gift` (map_values) | transform | medium | codes, synonym |  |  |
| 62 | `ORD_HDR.CNCL_RSN_CD` | `stock` · `customer` · `fraud` | (sem par) | no_match | easy |  |  |  |
| 63 | `ORD_HDR.SLS_REP_ID` | `8` · `6` · `4` | (sem par) | no_match | easy | internal |  |  |
| 64 | `ORD_HDR.ORD_SRC_IP` | `172.23.24.133` · `172.17.117.54` · `172.21.217.75` | (sem par) | no_match | easy | pii |  |  |
| 65 | `ORD_LN.LN_ID` | `1` · `2` · `3` | `order_items.id` (identity) | direct | medium | abbreviation |  |  |
| 66 | `ORD_LN.ORD_ID` | `1` · `2` · `3` | `order_items.order_id` (identity) | direct | easy |  |  |  |
| 67 | `ORD_LN.LN_NBR` | `1` · `2` · `3` | `order_items.line_number` (identity) | direct | medium | abbreviation |  |  |
| 68 | `ORD_LN.PROD_ID` | `3` · `22` · `5` | `order_items.product_id` (identity) | direct | easy |  |  |  |
| 69 | `ORD_LN.QTY` | `5` · `1` · `3` | `order_items.quantity` (identity) | direct | easy | abbreviation |  |  |
| 70 | `ORD_LN.UNIT_PRC_AMT` | `2205.27` · `265.18` · `1901.81` | `order_items.unit_price` (identity) | direct | easy |  |  |  |
| 71 | `ORD_LN.LN_DSCNT_PCT` | `0` · `20` · `5` | `order_items.discount_rate` (scale) | transform | hard | units | percent (15) to rate (0.15). |  |
| 72 | `ORD_LN.LN_TOT_AMT` | `11026.35` · `212.14` · `9509.05` | `order_items.line_total` (identity) | direct | medium | abbreviation |  |  |
| 73 | `ORD_LN.BKORD_FLG` | `N` · `Y` | (sem par) | no_match | easy |  |  |  |
| 74 | `ORD_LN.WHSE_CD` | `SP01` · `RJ02` · `PE03` | (sem par) | no_match | easy | internal |  |  |
| 75 | `SHPMT.SHPMT_ID` | `1` · `2` · `3` | `shipments.id` (identity) | direct | easy |  |  |  |
| 76 | `SHPMT.ORD_ID` | `2` · `4` · `5` | `shipments.order_id` (identity) | direct | easy |  |  |  |
| 77 | `SHPMT.CARR_CD` | `CORR` · `LOGG` · `AZUL` | `shipments.carrier` (map_values) | transform | medium | abbreviation, codes |  |  |
| 78 | `SHPMT.SVC_LVL_CD` | `EXP` · `STD` | `shipments.service_level` (map_values) | transform | medium | abbreviation, codes |  |  |
| 79 | `SHPMT.TRK_NBR` | `BR627686298C` · `BR963980190C` · `BR910495602A` | `shipments.tracking_code` (identity) | direct | medium | abbreviation |  |  |
| 80 | `SHPMT.SHP_DT` | `03/18/2022` · `03/07/2021` · `02/14/2021` | `shipments.shipped_on` (parse_date) | transform | medium | date_format | US month-first format. |  |
| 81 | `SHPMT.DLVR_DT` | `03/25/2022` · `03/10/2021` · `02/15/2021` | `shipments.delivered_on` (parse_date) | transform | medium | abbreviation, date_format |  |  |
| 82 | `SHPMT.EST_DLVR_DT` | `03/21/2022` · `03/25/2022` · `03/14/2021` | (sem par) | no_match | hard | decoy | Estimated date; delivered_on is the actual date. |  |
| 83 | `SHPMT.PKG_WT_OZ` | `742.06` · `957.83` · `827.24` | `shipments.package_weight_kg` (scale) | transform | hard | units |  |  |
| 84 | `SHPMT.FRT_CST_CENTS` | `9588` · `2075` · `5749` | `shipments.freight_cost` (scale) | transform | medium | abbreviation, units |  |  |
| 85 | `SHPMT.SIG_RQRD_FLG` | `N` · `Y` | (sem par) | no_match | easy |  |  |  |
| 86 | `PYMT.PYMT_ID` | `1` · `2` · `3` | `payments.id` (identity) | direct | easy |  |  |  |
| 87 | `PYMT.ORD_ID` | `1` · `2` · `3` | `payments.order_id` (identity) | direct | easy |  |  |  |
| 88 | `PYMT.PYMT_MTHD_CD` | `DC` · `CC` · `PX` | `payments.method` (map_values) | transform | medium | codes |  |  |
| 89 | `PYMT.INSTLMT_CNT` | `1` · `7` · `6` | `payments.installments` (identity) | direct | medium | abbreviation |  |  |
| 90 | `PYMT.PYMT_AMT` | `10114.64` · `21721.25` · `58.95` | `payments.amount` (identity) | direct | easy |  |  |  |
| 91 | `PYMT.PYMT_TS` | `2021-08-24 00:57:46` · `2022-03-16 15:06:10` · `2020-07-14 08:13:07` | `payments.paid_at` (identity) | direct | medium |  |  |  |
| 92 | `PYMT.PYMT_STS_CD` | `APR` · `RFD` | `payments.status` (map_values) | transform | hard | codes, decoy | REF is refused, RFD is refunded. |  |
| 93 | `PYMT.CARD_LST4` | `7607` · `4022` · `8105` | (sem par) | no_match | easy | pii |  |  |
| 94 | `PYMT.AUTH_CD` | `158831` · `131572` · `614635` | (sem par) | no_match | medium | decoy | Acquirer authorization code, not the gateway transaction id. |  |
| 95 | `PYMT.GTWY_TXN_ID` | `gw_669699479601` · `gw_232092759630` · `gw_868050831338` | `payments.transaction_reference` (identity) | direct | hard | synonym |  |  |
| 96 | `AUD_LOG.AUD_ID` | `1` · `2` · `3` | (sem par) | no_match | easy | no_table |  |  |
| 97 | `AUD_LOG.TBL_NM` | `ORD_HDR` | (sem par) | no_match | easy | no_table |  |  |
| 98 | `AUD_LOG.REC_ID` | `1` · `2` · `3` | (sem par) | no_match | easy | no_table |  |  |
| 99 | `AUD_LOG.ACTN_CD` | `I` | (sem par) | no_match | easy | no_table |  |  |
| 100 | `AUD_LOG.CHG_TS` | `2021-08-23 23:40:00` · `2022-03-16 14:04:00` · `2020-07-14 08:10:00` | (sem par) | no_match | medium | decoy, no_table |  |  |
| 101 | `AUD_LOG.USR_ID` | `U008` · `U006` · `U004` | (sem par) | no_match | easy | no_table |  |  |

Destinos preenchidos com valor fixo: `customers.country_code`, `orders.source_system`.

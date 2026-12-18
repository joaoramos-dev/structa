# Ficha de revisão: loja_b__plataforma_y (test)

Gerada por `structa-datagen review`. Marque **OK** ou descreva a correção na última coluna e registre a revisão em `datasets/REVIEW.md`.

Resumo: 94 source columns | categories: direct 38, merge 6, no_match 21, split 5, transform 24 | difficulty: easy 15, hard 28, medium 51 | tags: abbreviation 29, codes 13, date_format 8, decoy 11, internal 4, packed 6, pii 3, synonym 18, units 8

| # | Origem | Amostras | Destino (transformações) | Categoria | Dificuldade | Etiquetas | Nota | Revisão |
|---|---|---|---|---|---|---|---|---|
| 1 | `CLIENTES.CD_CLI` | `1` · `2` · `3` | `accounts.account_id` (identity) | direct | medium | abbreviation |  |  |
| 2 | `CLIENTES.NM_CLI` | `Araújo, Sarah` · `Rios, José Pedro` · `Silva, Gael` | `accounts.last_name` (split)<br>`accounts.first_name` (split) | split | hard | abbreviation, packed | NM_CLI is "Sobrenome, Nome". |  |
| 3 | `CLIENTES.NM_MAE` | `Maria Vitória Machado` · `Ana Sophia Alves` · `Mirella Rezende` | (sem par) | no_match | hard | decoy, pii | Mother's name, common in Brazilian records; not kept. |  |
| 4 | `CLIENTES.DS_EMAIL` | `albuquerquececilia1@example.com` · `mariahaparecida2@example.com` · `isaac163@example.com` | `accounts.email` (identity) | direct | easy |  |  |  |
| 5 | `CLIENTES.NR_TEL_DDD` | `18` · `81` · `64` | `accounts.phone` (concat) | merge | hard | abbreviation | DDD is the area code. |  |
| 6 | `CLIENTES.NR_TEL` | `998105824` · `911055611` · `901645497` | `accounts.phone` (concat) | merge | hard | abbreviation | DDD is the area code. |  |
| 7 | `CLIENTES.DT_NASC` | `10/12/1985` · `10/10/1970` · `05/08/1998` | `accounts.birth_date` (parse_date) | transform | medium | abbreviation, date_format |  |  |
| 8 | `CLIENTES.NR_CPF` | `564.367.240-52` · `463.275.596-62` · `253.394.956-63` | `accounts.tax_id` (identity) | direct | medium | synonym |  |  |
| 9 | `CLIENTES.NR_RG` | `571146616` · `318411648` · `674222700` | (sem par) | no_match | hard | decoy, pii | RG is a second identity document; tax_id is the CPF. |  |
| 10 | `CLIENTES.CD_SEXO` | `M` · `N` · `F` | (sem par) | no_match | easy |  |  |  |
| 11 | `CLIENTES.DT_CAD` | `02/04/2022 00:16:47` · `26/06/2020 14:02:46` · `12/09/2020 03:43:23` | `accounts.signup_at` (parse_date) | transform | hard | abbreviation, date_format, synonym |  |  |
| 12 | `CLIENTES.DT_ULT_ALT` | `18/11/2022` · `14/12/2020` · `11/04/2021` | (sem par) | no_match | medium | decoy | Last change date; the target has no such column. |  |
| 13 | `CLIENTES.DS_LOGRADOURO` | `Vale Cavalcanti` · `Núcleo Liz Campos` · `Rodovia Teixeira` | `accounts.street_address` (concat) | merge | hard | synonym |  |  |
| 14 | `CLIENTES.NR_ENDERECO` | `1999` · `2557` · `1409` | `accounts.street_address` (concat) | merge | hard | synonym |  |  |
| 15 | `CLIENTES.DS_COMPLEMENTO` | `Apto 304` · `Apto 47` · `Apto 58` | `accounts.address_line2` (identity) | direct | medium | synonym |  |  |
| 16 | `CLIENTES.DS_BAIRRO` | `Itaipu` · `Boa Viagem` · `Chácara Leonina` | `accounts.district` (identity) | direct | medium | synonym |  |  |
| 17 | `CLIENTES.NM_CIDADE` | `Novais` · `Cunha` · `Leão` | `accounts.city` (identity) | direct | easy |  |  |  |
| 18 | `CLIENTES.SG_UF` | `CE` · `RO` · `PB` | `accounts.state_code` (identity) | direct | medium | abbreviation |  |  |
| 19 | `CLIENTES.NR_CEP` | `19218-223` · `55761-296` · `78771-583` | `accounts.postal_code` (identity) | direct | medium | synonym |  |  |
| 20 | `CLIENTES.FL_ATIVO` | `S` · `N` | `accounts.active` (map_values) | transform | medium | codes |  |  |
| 21 | `CLIENTES.FL_ACEITA_EMAIL` | `N` · `S` | `accounts.email_opt_in` (map_values) | transform | medium | codes |  |  |
| 22 | `CLIENTES.TP_CLIENTE` | `A` · `V` · `P` | `accounts.tier` (map_values) | transform | hard | codes, synonym | V varejo, A atacado, P premium. |  |
| 23 | `CLIENTES.VL_LIMITE_CENT` | `90000` · `220000` · `340000` | `accounts.credit_limit` (scale) | transform | medium | units |  |  |
| 24 | `CLIENTES.QT_PONTOS` | `4882` · `4097` · `1761` | `accounts.loyalty_points` (identity) | direct | medium | abbreviation |  |  |
| 25 | `CLIENTES.CD_IDIOMA` | `POR` · `ING` | `accounts.locale` (map_values) | transform | medium | codes |  |  |
| 26 | `CLIENTES.CD_USU_CAD` | `USR01` · `USR02` · `USR03` | (sem par) | no_match | easy | internal |  |  |
| 27 | `CLIENTES.FL_EXCLUIDO` | `N` | (sem par) | no_match | medium | internal | Soft-delete flag. |  |
| 28 | `CLIENTES.DS_OBS` | `Cliente antigo` | (sem par) | no_match | hard | decoy | Customer remark; customer_note belongs to purchases. |  |
| 29 | `PRODUTOS.CD_PROD` | `1` · `2` · `3` | `catalog_items.item_id` (identity) | direct | medium | abbreviation |  |  |
| 30 | `PRODUTOS.CD_REF` | `SKU-00001` · `SKU-00002` · `SKU-00003` | `catalog_items.sku` (identity) | direct | hard | synonym |  |  |
| 31 | `PRODUTOS.DS_PROD` | `Ex Basic` · `Veniam Pro` · `Qui Max` | `catalog_items.title` (identity) | direct | medium | synonym |  |  |
| 32 | `PRODUTOS.DS_DETALHADA` | `Nesciunt eligendi ab quam repellat eveniet omnis.` · `A vel atque iste illum accusantium sint totam excepturi dolor dolor quasi.` · `Odio repudiandae quasi molestiae unde sapiente dolorum.` | `catalog_items.long_description` (identity) | direct | medium |  |  |  |
| 33 | `PRODUTOS.NM_MARCA` | `Montenegro Co` · `Pastor Co` · `Brito Co` | `catalog_items.brand` (identity) | direct | easy |  |  |  |
| 34 | `PRODUTOS.CD_CATEG_SUB` | `20.3` · `50.5` · `20.2` | `catalog_items.category` (split, map_values)<br>`catalog_items.subcategory` (split, cast) | split | hard | codes, packed |  |  |
| 35 | `PRODUTOS.VL_VENDA` | `2206.69` · `2150.66` · `233.11` | `catalog_items.list_price` (identity) | direct | medium | synonym |  |  |
| 36 | `PRODUTOS.VL_CUSTO` | `844.65` · `1645.14` · `177.67` | `catalog_items.unit_cost` (identity) | direct | easy |  |  |  |
| 37 | `PRODUTOS.PS_BRUTO_G` | `14090` · `12149` · `7988` | `catalog_items.weight_kg` (scale) | transform | medium | abbreviation, units |  |  |
| 38 | `PRODUTOS.DS_DIMENSOES` | `27x748x251` · `21x826x65` · `627x269x385` | `catalog_items.height_cm` (split, scale)<br>`catalog_items.width_cm` (split, scale)<br>`catalog_items.depth_cm` (split, scale) | split | hard | packed, units | DS_DIMENSOES is "AxLxP" in millimetres. |  |
| 39 | `PRODUTOS.FL_ATIVO` | `S` · `N` | `catalog_items.enabled` (map_values) | transform | medium | codes, decoy | Same name as CLIENTES.FL_ATIVO, different target. |  |
| 40 | `PRODUTOS.QT_ESTOQUE` | `599` · `315` · `285` | `catalog_items.stock_on_hand` (identity) | direct | medium | abbreviation |  |  |
| 41 | `PRODUTOS.QT_EST_MIN` | `16` · `42` · `12` | (sem par) | no_match | easy |  |  |  |
| 42 | `PRODUTOS.DT_CAD_PROD` | `24/04/2018` · `24/12/2019` · `12/03/2018` | `catalog_items.listed_on` (parse_date) | transform | hard | abbreviation, date_format, synonym |  |  |
| 43 | `PRODUTOS.CD_FORNEC` | `133` · `138` · `126` | (sem par) | no_match | easy |  |  |  |
| 44 | `PRODUTOS.CD_NCM` | `27399799` · `58507354` · `76093277` | (sem par) | no_match | easy |  | Tax classification code. |  |
| 45 | `PRODUTOS.PC_ICMS` | `7.00` · `12.00` · `18.00` | (sem par) | no_match | medium | decoy | Tax rate in percent, not a discount. |  |
| 46 | `PEDIDOS.NR_PED` | `1` · `2` · `3` | `purchases.purchase_id` (identity) | direct | medium | abbreviation |  |  |
| 47 | `PEDIDOS.CD_CLI` | `9` · `43` · `44` | `purchases.account_id` (identity) | direct | medium | abbreviation |  |  |
| 48 | `PEDIDOS.DT_PED` | `06/10/2021 01:34` · `05/08/2023 18:52` · `08/01/2022 05:59` | `purchases.ordered_at` (parse_date) | transform | medium | abbreviation, date_format |  |  |
| 49 | `PEDIDOS.ST_PED` | `ET` · `EN` · `AB` | `purchases.state` (map_values) | transform | hard | codes | EN enviado (shipped) vs ET entregue (delivered). |  |
| 50 | `PEDIDOS.CD_CANAL` | `APP` · `SITE` · `LOJA` | `purchases.sales_channel` (map_values) | transform | medium | codes |  |  |
| 51 | `PEDIDOS.VL_MERC` | `5994.70` · `10413.34` · `16098.57` | `purchases.items_total` (identity) | direct | hard | abbreviation, synonym | Valor das mercadorias, the subtotal before freight and discount. |  |
| 52 | `PEDIDOS.VL_FRETE` | `14.90` · `29.90` · `0.00` | `purchases.freight_amount` (identity) | direct | medium | abbreviation |  |  |
| 53 | `PEDIDOS.VL_DESC` | `0.00` · `1659.10` · `1388.81` | `purchases.discount_amount` (identity) | direct | medium | abbreviation |  |  |
| 54 | `PEDIDOS.VL_IMPOSTO` | `539.52` · `937.20` · `1448.87` | (sem par) | no_match | medium | decoy |  |  |
| 55 | `PEDIDOS.VL_TOTAL` | `6009.60` · `10443.24` · `16098.57` | `purchases.grand_total` (identity) | direct | easy |  |  |  |
| 56 | `PEDIDOS.DS_END_ENTREGA` | `Estação da Cruz, 2190;Vieira;RJ;31523-022` · `Fazenda de Lopes, 2774;Ferreira;ES;34892-634` · `Estação Castro, 3223;Ribeiro;PR;37061-309` | `purchases.delivery_line1` (split)<br>`purchases.delivery_city` (split)<br>`purchases.delivery_state` (split)<br>`purchases.delivery_postcode` (split) | split | hard | packed |  |  |
| 57 | `PEDIDOS.DS_END_COBRANCA` | `Estação da Cruz, 2190;Vieira;RJ;31523-022` · `Fazenda de Lopes, 2774;Ferreira;ES;34892-634` · `Praça Julia da Luz, 1204;Monteiro;PE;43289-526` | (sem par) | no_match | hard | decoy, packed | Billing address. |  |
| 58 | `PEDIDOS.CD_CUPOM` | `PROMO30` · `PROMO73` · `PROMO68` | `purchases.promo_code` (identity) | direct | medium | synonym |  |  |
| 59 | `PEDIDOS.DS_OBS_PED` | `Ligar antes` · `Deixar na portaria` | `purchases.customer_note` (identity) | direct | medium | abbreviation |  |  |
| 60 | `PEDIDOS.FL_PRESENTE` | `N` · `S` | `purchases.gift` (map_values) | transform | medium | codes |  |  |
| 61 | `PEDIDOS.DS_MOTIVO_CANC` | `FRAUDE` · `CLIENTE` · `ESTOQUE` | `purchases.cancellation_reason` (map_values) | transform | medium | codes |  |  |
| 62 | `PEDIDOS.NR_NF` | `788399319` · `980314260` · `057683435` | (sem par) | no_match | hard | decoy | Invoice (nota fiscal) number, not the order number. |  |
| 63 | `PEDIDOS.CD_VENDEDOR` | `8` · `5` · `4` | (sem par) | no_match | easy | internal |  |  |
| 64 | `ITENS_PEDIDO.ID_ITEM` | `1` · `2` · `3` | `purchase_lines.line_id` (identity) | direct | medium |  |  |  |
| 65 | `ITENS_PEDIDO.NR_PED` | `1` · `2` · `3` | `purchase_lines.purchase_id` (identity) | direct | medium | abbreviation |  |  |
| 66 | `ITENS_PEDIDO.NR_ITEM` | `1` · `2` · `3` | `purchase_lines.position` (identity) | direct | hard | synonym |  |  |
| 67 | `ITENS_PEDIDO.CD_PROD` | `3` · `7` · `12` | `purchase_lines.item_id` (identity) | direct | medium | abbreviation |  |  |
| 68 | `ITENS_PEDIDO.QT_ITEM` | `5` · `4` · `3` | `purchase_lines.qty` (identity) | direct | medium | abbreviation |  |  |
| 69 | `ITENS_PEDIDO.VL_UNIT_CENT` | `23311` · `32319` · `137688` | `purchase_lines.unit_price` (scale) | transform | medium | units |  |  |
| 70 | `ITENS_PEDIDO.PC_DESC` | `10` · `5` · `15` | `purchase_lines.discount_ratio` (scale) | transform | hard | abbreviation, units |  |  |
| 71 | `ITENS_PEDIDO.VL_TOT_ITEM` | `1049.00` · `1228.12` · `3717.58` | `purchase_lines.amount` (identity) | direct | medium | abbreviation |  |  |
| 72 | `ITENS_PEDIDO.CD_DEPOSITO` | `SP01` · `RJ02` · `PE03` | (sem par) | no_match | easy | internal |  |  |
| 73 | `ITENS_PEDIDO.FL_ENCOMENDA` | `N` · `S` | (sem par) | no_match | easy |  |  |  |
| 74 | `ENTREGAS.CD_ENTREGA` | `1` · `2` · `3` | `deliveries.delivery_id` (identity) | direct | medium | abbreviation |  |  |
| 75 | `ENTREGAS.NR_PED` | `1` · `2` · `3` | `deliveries.purchase_id` (identity) | direct | medium | abbreviation |  |  |
| 76 | `ENTREGAS.DS_TRANSP_SERV` | `Correios\|Normal` · `Jadlog\|Normal` · `Correios\|Expressa` | `deliveries.carrier` (split, map_values)<br>`deliveries.service_level` (split, map_values) | split | hard | codes, packed |  |  |
| 77 | `ENTREGAS.CD_RASTREIO` | `BR153281452A` · `BR591476003C` · `BR518946232B` | `deliveries.tracking_number` (identity) | direct | medium | synonym |  |  |
| 78 | `ENTREGAS.DT_ENVIO` | `07/10/2021` · `06/08/2023` · `10/01/2022` | `deliveries.dispatched_on` (parse_date) | transform | medium | date_format |  |  |
| 79 | `ENTREGAS.DT_ENTREGA` | `08/10/2021` · `13/08/2023` · `13/01/2022` | `deliveries.delivered_on` (parse_date) | transform | medium | date_format |  |  |
| 80 | `ENTREGAS.DT_PREV_ENTREGA` | `11/10/2021` · `13/08/2023` · `19/01/2022` | (sem par) | no_match | hard | decoy | Expected date; delivered_on is the actual date. |  |
| 81 | `ENTREGAS.PS_PACOTE_G` | `29196` · `23175` · `11783` | `deliveries.parcel_weight_kg` (scale) | transform | medium | abbreviation, units |  |  |
| 82 | `ENTREGAS.VL_FRETE_CENT` | `11860` · `9350` · `5492` | `deliveries.shipping_cost` (scale) | transform | hard | decoy, units | Carrier cost of the delivery, not the freight charged on the order (PEDIDOS.VL_FRETE). |  |
| 83 | `ENTREGAS.FL_ASSINATURA` | `N` · `S` | (sem par) | no_match | easy |  |  |  |
| 84 | `PAGAMENTOS.CD_PAGTO` | `1` · `2` · `3` | `payments.payment_id` (identity) | direct | medium | abbreviation |  |  |
| 85 | `PAGAMENTOS.NR_PED` | `1` · `2` · `3` | `payments.purchase_id` (identity) | direct | medium | abbreviation |  |  |
| 86 | `PAGAMENTOS.TP_PAGTO` | `CRED` · `BOL` · `PIX` | `payments.method` (map_values) | transform | medium | codes |  |  |
| 87 | `PAGAMENTOS.QT_PARCELAS` | `5` · `2` · `1` | `payments.installments` (identity) | direct | medium | synonym |  |  |
| 88 | `PAGAMENTOS.VL_PAGO_CENT` | `600960` · `1044324` · `1609857` | `payments.amount_paid` (scale) | transform | medium | units |  |  |
| 89 | `PAGAMENTOS.DT_PAGTO` | `20211006` · `20230805` · `20220108` | `payments.paid_at` (concat, parse_date) | merge | hard | date_format |  |  |
| 90 | `PAGAMENTOS.HR_PAGTO` | `024453` · `205109` · `064644` | `payments.paid_at` (concat, parse_date) | merge | hard | date_format |  |  |
| 91 | `PAGAMENTOS.ST_PAGTO` | `APROV` · `ESTOR` | `payments.status` (map_values) | transform | hard | codes | ESTOR is estornado (refunded). |  |
| 92 | `PAGAMENTOS.NR_AUTORIZ` | `841176` · `894579` · `483350` | (sem par) | no_match | medium |  |  |  |
| 93 | `PAGAMENTOS.NR_CARTAO_MASC` | `**** 4960` · `**** 2066` · `**** 5799` | (sem par) | no_match | easy | pii |  |  |
| 94 | `PAGAMENTOS.CD_TRANSACAO` | `gw_330937940304` · `gw_655216720766` · `gw_459727040922` | `payments.gateway_reference` (identity) | direct | hard | synonym |  |  |

Destinos preenchidos com valor fixo: `accounts.country`, `purchases.currency_code`, `purchases.origin`.

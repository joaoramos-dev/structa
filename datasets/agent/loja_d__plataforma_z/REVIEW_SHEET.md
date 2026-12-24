# Ficha de revisão: loja_d__plataforma_z (agent)

Gerada por `structa-datagen review`. Marque **OK** ou descreva a correção na última coluna e registre a revisão em `datasets/REVIEW.md`.

Resumo: 63 source columns | categories: direct 32, no_match 9, transform 22 | difficulty: easy 11, hard 28, medium 24 | tags: abbreviation 20, codes 12, date_format 6, decoy 3, internal 3, shared 22, swapped 5, synonym 6, units 4

| # | Origem | Amostras | Destino (transformações) | Categoria | Dificuldade | Etiquetas | Nota | Revisão |
|---|---|---|---|---|---|---|---|---|
| 1 | `PESSOA.COD_PES` | `1` · `2` · `3` | `members.member_id` (identity) | direct | medium | abbreviation |  |  |
| 2 | `PESSOA.NOME_PES` | `João Pedro Mendes` · `Ana Lívia Lopes` · `Evelyn Mendes` | `members.full_name` (identity) | direct | easy | abbreviation |  |  |
| 3 | `PESSOA.MAIL_PES` | `tferreira1@example.com` · `heitor162@example.com` · `caleb343@example.com` | `members.email` (identity) | direct | easy |  |  |  |
| 4 | `PESSOA.CGC_PES` | `250.102.832-55` · `117.394.195-96` · `570.813.791-68` | `members.tax_number` (identity) | direct | medium | synonym |  |  |
| 5 | `PESSOA.DT1_PES` | `13/06/1991` · `15/01/1985` · `27/11/1958` | `members.born_on` (parse_date) | transform | hard | date_format, shared | DT1 is the birth date; the name does not say. |  |
| 6 | `PESSOA.DT2_PES` | `10/08/2020` · `24/08/2021` · `26/11/2023` | `members.joined_on` (parse_date) | transform | hard | date_format, shared | DT2 is the sign-up date; the name does not say. |  |
| 7 | `PESSOA.CID_PES` | `Siqueira` · `Rezende` · `Guerra do Amparo` | `members.city` (identity) | direct | easy | abbreviation |  |  |
| 8 | `PESSOA.UF_PES` | `PI` · `PR` · `MG` | `members.region` (identity) | direct | medium | synonym |  |  |
| 9 | `PESSOA.SIT_PES`<br>1 = inativo, 2 = ativo | `2` · `1` | `members.active` (map_values: 1=false, 2=true) | transform | hard | codes, swapped | Here 1 is inactive; in loja_c 1 is active. |  |
| 10 | `PESSOA.CLASSE_PES` | `2` · `1` · `3` | `members.tier` (map_values: 1=vip, 2=retail, 3=wholesale) | transform | hard | codes, shared |  |  |
| 11 | `PESSOA.IDIOMA_PES`<br>1 = inglês, 2 = português | `2` · `1` | `members.language` (map_values: 1=en, 2=pt) | transform | hard | codes, swapped | Here 1 is English; in loja_c 1 is Portuguese. |  |
| 12 | `PESSOA.LIMITE_PES` | `960000` · `950000` · `810000` | `members.credit_limit` (scale) | transform | hard | shared, units | Cents; the name does not say. |  |
| 13 | `PESSOA.OBS_PES` | `Cliente antigo` | (sem par) | no_match | easy |  | Free-text remark. |  |
| 14 | `PESSOA.USU_PES` | `U01` · `U02` · `U03` | (sem par) | no_match | easy | internal |  |  |
| 15 | `PRODUTO.COD_PRD` | `1` · `2` · `3` | `goods.good_id` (identity) | direct | medium | abbreviation |  |  |
| 16 | `PRODUTO.REF_PRD` | `SKU-00001` · `SKU-00002` · `SKU-00003` | `goods.sku` (identity) | direct | medium | synonym |  |  |
| 17 | `PRODUTO.NOME_PRD` | `Ex Pro` · `Hic Pro` · `Non Lite` | `goods.title` (identity) | direct | easy | synonym |  |  |
| 18 | `PRODUTO.GRUPO_PRD` | `C` · `A` · `B` | `goods.category` (map_values: A=toys, B=books, C=home, D=beauty, E=electronics, F=sports) | transform | hard | codes, shared |  |  |
| 19 | `PRODUTO.VL1_PRD` | `1714.65` · `216.82` · `922.94` | `goods.cost` (identity) | direct | hard | shared | VL1 is the cost and VL2 the price. |  |
| 20 | `PRODUTO.VL2_PRD` | `2277.21` · `461.45` · `1423.82` | `goods.price` (identity) | direct | hard | shared |  |  |
| 21 | `PRODUTO.PESO_PRD` | `240` · `134` · `118` | `goods.weight_kg` (scale) | transform | hard | shared, units | Hectograms (100 g); the name does not say. |  |
| 22 | `PRODUTO.SIT_PRD`<br>1 = inativo, 2 = ativo | `2` · `1` | `goods.available` (map_values: 1=false, 2=true) | transform | hard | codes, swapped |  |  |
| 23 | `PRODUTO.QTDE_PRD` | `549` · `556` · `389` | `goods.stock` (identity) | direct | medium | abbreviation |  |  |
| 24 | `PRODUTO.FOR_PRD` | `107` · `101` · `100` | (sem par) | no_match | easy |  | Supplier. |  |
| 25 | `PRODUTO.NCM_PRD` | `41728858` · `42458746` · `32764885` | (sem par) | no_match | easy |  | Tax classification code. |  |
| 26 | `VENDA.NUM_VEN` | `1` · `2` · `3` | `sales.sale_id` (identity) | direct | medium | abbreviation |  |  |
| 27 | `VENDA.PES_VEN` | `11` · `26` · `1` | `sales.member_id` (identity) | direct | medium | abbreviation |  |  |
| 28 | `VENDA.DATA_HORA_VEN` | `01/03/2022 19:14` · `16/12/2022 20:55` · `16/08/2022 06:02` | `sales.sold_at` (parse_date) | transform | medium | abbreviation, date_format |  |  |
| 29 | `VENDA.SIT_VEN` | `40` · `30` · `50` | `sales.status` (map_values: 10=pending, 20=cancelled, 30=paid, 40=delivered, 50=shipped) | transform | hard | codes, shared | The numbers do not follow the order of the process. |  |
| 30 | `VENDA.CANAL_VEN` | `M` · `L` · `K` | `sales.channel` (map_values: K=store, L=web, M=app) | transform | hard | codes, shared |  |  |
| 31 | `VENDA.VL1_VEN` | `0.00` · `526.14` · `535.37` | `sales.discount` (identity) | direct | hard | shared | VL1 discount, VL2 goods, VL3 total, VL4 freight. |  |
| 32 | `VENDA.VL2_VEN` | `11232.83` · `4965.34` · `9258.26` | `sales.subtotal` (identity) | direct | hard | shared |  |  |
| 33 | `VENDA.VL3_VEN` | `11232.83` · `4985.24` · `9258.26` | `sales.total` (identity) | direct | hard | shared |  |  |
| 34 | `VENDA.VL4_VEN` | `0.00` · `19.90` · `29.90` | `sales.shipping` (identity) | direct | hard | shared |  |  |
| 35 | `VENDA.MOTIVO_VEN`<br>1 = desistência do cliente, 2 = fraude, 3 = falta de estoque | `1` · `3` · `2` | `sales.cancel_reason` (map_values: 1=customer, 2=fraud, 3=stock) | transform | hard | codes, swapped |  |  |
| 36 | `VENDA.CUP_VEN` | `PROMO23` · `PROMO81` · `PROMO16` | `sales.coupon` (identity) | direct | medium | abbreviation |  |  |
| 37 | `VENDA.NF_VEN` | `397410249` · `457876771` · `840244829` | (sem par) | no_match | medium | decoy | Invoice number. |  |
| 38 | `VENDA.VEND_VEN` | `11` · `1` · `8` | (sem par) | no_match | easy | internal | Sales representative. |  |
| 39 | `VENDA_ITEM.COD_VIT` | `1` · `2` · `3` | `sale_lines.line_id` (identity) | direct | medium | abbreviation |  |  |
| 40 | `VENDA_ITEM.VEN_VIT` | `1` · `2` · `3` | `sale_lines.sale_id` (identity) | direct | medium | abbreviation |  |  |
| 41 | `VENDA_ITEM.SEQ_VIT` | `1` · `2` · `3` | `sale_lines.position` (identity) | direct | medium | synonym |  |  |
| 42 | `VENDA_ITEM.PRD_VIT` | `25` · `6` · `22` | `sale_lines.good_id` (identity) | direct | medium | abbreviation |  |  |
| 43 | `VENDA_ITEM.QTDE_VIT` | `2` · `5` · `4` | `sale_lines.quantity` (identity) | direct | easy | abbreviation |  |  |
| 44 | `VENDA_ITEM.VL_UNIT_VIT` | `106233` · `230360` · `167342` | `sale_lines.unit_price` (scale) | transform | hard | shared, units | Cents, while the line total is in reais. |  |
| 45 | `VENDA_ITEM.VLT_VIT` | `2018.43` · `9214.40` · `2677.47` | `sale_lines.line_total` (identity) | direct | medium | abbreviation |  |  |
| 46 | `VENDA_ITEM.DEP_VIT` | `SP01` · `RJ02` · `PE03` | (sem par) | no_match | easy | internal | Warehouse. |  |
| 47 | `REMESSA.COD_REM` | `1` · `2` · `3` | `parcels.parcel_id` (identity) | direct | medium | abbreviation |  |  |
| 48 | `REMESSA.VEN_REM` | `1` · `3` · `4` | `parcels.sale_id` (identity) | direct | medium | abbreviation |  |  |
| 49 | `REMESSA.TRANSP_REM` | `T3` · `T2` · `T4` | `parcels.carrier` (map_values: T1=loggi, T2=correios, T3=azul_cargo, T4=jadlog) | transform | hard | codes, shared |  |  |
| 50 | `REMESSA.SERVICO_REM`<br>1 = expresso, 2 = normal | `2` · `1` | `parcels.service` (map_values: 1=express, 2=standard) | transform | hard | codes, swapped |  |  |
| 51 | `REMESSA.RASTRO_REM` | `BR909762938C` · `BR535048377A` · `BR472523878A` | `parcels.tracking` (identity) | direct | medium | abbreviation |  |  |
| 52 | `REMESSA.DT1_REM` | `10/03/2022` · `23/08/2022` · `28/06/2020` | (sem par) | no_match | hard | decoy, shared | Expected delivery date. |  |
| 53 | `REMESSA.DT2_REM` | `02/03/2022` · `17/08/2022` · `19/06/2020` | `parcels.shipped_on` (parse_date) | transform | hard | date_format, shared | DT1 expected, DT2 shipped, DT3 delivered. |  |
| 54 | `REMESSA.DT3_REM` | `10/03/2022` · `27/08/2022` · `29/06/2020` | `parcels.delivered_on` (parse_date) | transform | hard | date_format, shared |  |  |
| 55 | `RECEBIMENTO.COD_RCB` | `1` · `2` · `3` | `receipts.receipt_id` (identity) | direct | medium | abbreviation |  |  |
| 56 | `RECEBIMENTO.VEN_RCB` | `1` · `2` · `3` | `receipts.sale_id` (identity) | direct | medium | abbreviation |  |  |
| 57 | `RECEBIMENTO.FORMA_RCB` | `3` · `4` · `2` | `receipts.method` (map_values: 1=pix, 2=boleto, 3=debit_card, 4=credit_card) | transform | hard | codes, shared |  |  |
| 58 | `RECEBIMENTO.PAR_RCB` | `1` · `9` · `6` | `receipts.installments` (identity) | direct | medium | abbreviation |  |  |
| 59 | `RECEBIMENTO.VLR_RCB` | `1123283` · `498524` · `925826` | `receipts.amount` (scale) | transform | hard | shared, units | Cents; the name does not say. |  |
| 60 | `RECEBIMENTO.DAT_RCB` | `01/03/2022` · `16/12/2022` · `16/08/2022` | `receipts.received_on` (parse_date) | transform | medium | date_format |  |  |
| 61 | `RECEBIMENTO.SIT_RCB` | `2` · `1` | `receipts.status` (map_values: 1=refunded, 2=approved) | transform | hard | codes, shared |  |  |
| 62 | `RECEBIMENTO.AUT_RCB` | `864679` · `040102` · `058362` | (sem par) | no_match | medium | decoy | Authorization code. |  |
| 63 | `RECEBIMENTO.NSU_RCB` | `gw_261192192912` · `gw_192900432532` · `gw_447851828489` | `receipts.gateway_ref` (identity) | direct | hard | synonym |  |  |

Destinos preenchidos com valor fixo: `sales.currency`.

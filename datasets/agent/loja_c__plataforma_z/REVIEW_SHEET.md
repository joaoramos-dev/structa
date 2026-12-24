# Ficha de revisão: loja_c__plataforma_z (agent)

Gerada por `structa-datagen review`. Marque **OK** ou descreva a correção na última coluna e registre a revisão em `datasets/REVIEW.md`.

Resumo: 63 source columns | categories: direct 32, no_match 9, transform 22 | difficulty: easy 11, hard 28, medium 24 | tags: abbreviation 20, codes 12, date_format 6, decoy 3, internal 3, shared 22, swapped 5, synonym 6, units 4

| # | Origem | Amostras | Destino (transformações) | Categoria | Dificuldade | Etiquetas | Nota | Revisão |
|---|---|---|---|---|---|---|---|---|
| 1 | `CAD_PES.PES_COD` | `1` · `2` · `3` | `members.member_id` (identity) | direct | medium | abbreviation |  |  |
| 2 | `CAD_PES.PES_NOM` | `Ayla Martins` · `Letícia Alves` · `Bernardo Santos` | `members.full_name` (identity) | direct | easy | abbreviation |  |  |
| 3 | `CAD_PES.PES_MAIL` | `mcasa-grande1@example.com` · `amarques2@example.com` · `isales3@example.com` | `members.email` (identity) | direct | easy |  |  |  |
| 4 | `CAD_PES.PES_DOC` | `448.557.252-85` · `776.650.263-11` · `065.056.669-66` | `members.tax_number` (identity) | direct | medium | synonym |  |  |
| 5 | `CAD_PES.PES_DT1` | `09/03/1996` · `19/10/1989` · `27/01/1997` | `members.born_on` (parse_date) | transform | hard | date_format, shared | DT1 is the birth date; the name does not say. |  |
| 6 | `CAD_PES.PES_DT2` | `18/05/2021` · `25/04/2021` · `20/03/2022` | `members.joined_on` (parse_date) | transform | hard | date_format, shared | DT2 is the sign-up date; the name does not say. |  |
| 7 | `CAD_PES.PES_CID` | `Albuquerque da Serra` · `Dias de Siqueira` · `Pimenta Paulista` | `members.city` (identity) | direct | easy | abbreviation |  |  |
| 8 | `CAD_PES.PES_UF` | `RJ` · `SE` · `PA` | `members.region` (identity) | direct | medium | synonym |  |  |
| 9 | `CAD_PES.PES_SIT` | `1` · `2` | `members.active` (map_values: 1=true, 2=false) | transform | hard | codes, swapped | Here 1 is active; in loja_d 1 is inactive. |  |
| 10 | `CAD_PES.PES_CLS` | `2` · `3` · `1` | `members.tier` (map_values: 1=vip, 2=retail, 3=wholesale) | transform | hard | codes, shared |  |  |
| 11 | `CAD_PES.PES_IDI` | `2` · `1` | `members.language` (map_values: 1=pt, 2=en) | transform | hard | codes, swapped | Here 1 is Portuguese; in loja_d 1 is English. |  |
| 12 | `CAD_PES.PES_LIM` | `70000` · `830000` · `880000` | `members.credit_limit` (scale) | transform | hard | shared, units | Cents; the name does not say. |  |
| 13 | `CAD_PES.PES_OBS` | `Cliente antigo` | (sem par) | no_match | easy |  | Free-text remark. |  |
| 14 | `CAD_PES.PES_USU` | `U01` · `U02` · `U03` | (sem par) | no_match | easy | internal |  |  |
| 15 | `CAD_ITM.ITM_COD` | `1` · `2` · `3` | `goods.good_id` (identity) | direct | medium | abbreviation |  |  |
| 16 | `CAD_ITM.ITM_REF` | `SKU-00001` · `SKU-00002` · `SKU-00003` | `goods.sku` (identity) | direct | medium | synonym |  |  |
| 17 | `CAD_ITM.ITM_NOM` | `Animi Plus` · `Ipsam Basic` · `Consectetur Max` | `goods.title` (identity) | direct | easy | synonym |  |  |
| 18 | `CAD_ITM.ITM_GRP` | `C` · `B` · `D` | `goods.category` (map_values: A=toys, B=books, C=home, D=beauty, E=electronics, F=sports) | transform | hard | codes, shared |  |  |
| 19 | `CAD_ITM.ITM_VL1` | `61.73` · `344.73` · `923.22` | `goods.cost` (identity) | direct | hard | shared | VL1 is the cost and VL2 the price. |  |
| 20 | `CAD_ITM.ITM_VL2` | `163.74` · `495.51` · `2460.64` | `goods.price` (identity) | direct | hard | shared |  |  |
| 21 | `CAD_ITM.ITM_PESO` | `247` · `16` · `248` | `goods.weight_kg` (scale) | transform | hard | shared, units | Hectograms (100 g); the name does not say. |  |
| 22 | `CAD_ITM.ITM_SIT` | `1` · `2` | `goods.available` (map_values: 1=true, 2=false) | transform | hard | codes, swapped |  |  |
| 23 | `CAD_ITM.ITM_QTD` | `5` · `513` · `821` | `goods.stock` (identity) | direct | medium | abbreviation |  |  |
| 24 | `CAD_ITM.ITM_FOR` | `102` · `134` · `130` | (sem par) | no_match | easy |  | Supplier. |  |
| 25 | `CAD_ITM.ITM_NCM` | `78243181` · `59391536` · `42011165` | (sem par) | no_match | easy |  | Tax classification code. |  |
| 26 | `MOV_VDA.VDA_NUM` | `1` · `2` · `3` | `sales.sale_id` (identity) | direct | medium | abbreviation |  |  |
| 27 | `MOV_VDA.VDA_PES` | `45` · `33` · `26` | `sales.member_id` (identity) | direct | medium | abbreviation |  |  |
| 28 | `MOV_VDA.VDA_DTH` | `02/01/2021 16:11` · `08/03/2021 15:07` · `04/11/2023 18:36` | `sales.sold_at` (parse_date) | transform | medium | abbreviation, date_format |  |  |
| 29 | `MOV_VDA.VDA_SIT` | `40` · `10` · `20` | `sales.status` (map_values: 10=pending, 20=cancelled, 30=paid, 40=delivered, 50=shipped) | transform | hard | codes, shared | The numbers do not follow the order of the process. |  |
| 30 | `MOV_VDA.VDA_CAN` | `L` · `K` · `M` | `sales.channel` (map_values: K=store, L=web, M=app) | transform | hard | codes, shared |  |  |
| 31 | `MOV_VDA.VDA_VL1` | `547.63` · `0.00` · `898.56` | `sales.discount` (identity) | direct | hard | shared | VL1 discount, VL2 goods, VL3 total, VL4 freight. |  |
| 32 | `MOV_VDA.VDA_VL2` | `5476.32` · `6643.24` · `10089.83` | `sales.subtotal` (identity) | direct | hard | shared |  |  |
| 33 | `MOV_VDA.VDA_VL3` | `4958.59` · `6643.24` · `10119.73` | `sales.total` (identity) | direct | hard | shared |  |  |
| 34 | `MOV_VDA.VDA_VL4` | `29.90` · `0.00` · `49.90` | `sales.shipping` (identity) | direct | hard | shared |  |  |
| 35 | `MOV_VDA.VDA_MOT` | `1` · `3` · `2` | `sales.cancel_reason` (map_values: 1=stock, 2=customer, 3=fraud) | transform | hard | codes, swapped |  |  |
| 36 | `MOV_VDA.VDA_CUP` | `PROMO34` · `PROMO57` · `PROMO14` | `sales.coupon` (identity) | direct | medium | abbreviation |  |  |
| 37 | `MOV_VDA.VDA_NF` | `068299039` · `509410020` · `297447675` | (sem par) | no_match | medium | decoy | Invoice number. |  |
| 38 | `MOV_VDA.VDA_VEND` | `9` · `8` · `1` | (sem par) | no_match | easy | internal | Sales representative. |  |
| 39 | `MOV_ITV.ITV_COD` | `1` · `2` · `3` | `sale_lines.line_id` (identity) | direct | medium | abbreviation |  |  |
| 40 | `MOV_ITV.ITV_VDA` | `1` · `2` · `3` | `sale_lines.sale_id` (identity) | direct | medium | abbreviation |  |  |
| 41 | `MOV_ITV.ITV_SEQ` | `1` · `2` · `3` | `sale_lines.position` (identity) | direct | medium | synonym |  |  |
| 42 | `MOV_ITV.ITV_ITM` | `24` · `3` · `8` | `sale_lines.good_id` (identity) | direct | medium | abbreviation |  |  |
| 43 | `MOV_ITV.ITV_QTD` | `2` · `1` · `5` | `sale_lines.quantity` (identity) | direct | easy | abbreviation |  |  |
| 44 | `MOV_ITV.ITV_VLU` | `163087` · `246064` · `123329` | `sale_lines.unit_price` (scale) | transform | hard | shared, units | Cents, while the line total is in reais. |  |
| 45 | `MOV_ITV.ITV_VLT` | `3261.74` · `2214.58` · `4933.16` | `sale_lines.line_total` (identity) | direct | medium | abbreviation |  |  |
| 46 | `MOV_ITV.ITV_DEP` | `RJ02` · `PE03` · `SP01` | (sem par) | no_match | easy | internal | Warehouse. |  |
| 47 | `MOV_ENT.ENT_COD` | `1` · `2` · `3` | `parcels.parcel_id` (identity) | direct | medium | abbreviation |  |  |
| 48 | `MOV_ENT.ENT_VDA` | `1` · `4` · `5` | `parcels.sale_id` (identity) | direct | medium | abbreviation |  |  |
| 49 | `MOV_ENT.ENT_TRP` | `T3` · `T1` · `T4` | `parcels.carrier` (map_values: T1=loggi, T2=correios, T3=azul_cargo, T4=jadlog) | transform | hard | codes, shared |  |  |
| 50 | `MOV_ENT.ENT_SRV` | `2` · `1` | `parcels.service` (map_values: 1=standard, 2=express) | transform | hard | codes, swapped |  |  |
| 51 | `MOV_ENT.ENT_RAS` | `BR310339414C` · `BR300390223D` · `BR728051277C` | `parcels.tracking` (identity) | direct | medium | abbreviation |  |  |
| 52 | `MOV_ENT.ENT_DT1` | `11/01/2021` · `23/06/2020` · `23/08/2023` | (sem par) | no_match | hard | decoy, shared | Expected delivery date. |  |
| 53 | `MOV_ENT.ENT_DT2` | `06/01/2021` · `20/06/2020` · `13/08/2023` | `parcels.shipped_on` (parse_date) | transform | hard | date_format, shared | DT1 expected, DT2 shipped, DT3 delivered. |  |
| 54 | `MOV_ENT.ENT_DT3` | `09/01/2021` · `28/06/2020` · `24/08/2023` | `parcels.delivered_on` (parse_date) | transform | hard | date_format, shared |  |  |
| 55 | `MOV_REC.REC_COD` | `1` · `2` · `3` | `receipts.receipt_id` (identity) | direct | medium | abbreviation |  |  |
| 56 | `MOV_REC.REC_VDA` | `1` · `3` · `4` | `receipts.sale_id` (identity) | direct | medium | abbreviation |  |  |
| 57 | `MOV_REC.REC_FRM` | `1` · `4` · `3` | `receipts.method` (map_values: 1=pix, 2=boleto, 3=debit_card, 4=credit_card) | transform | hard | codes, shared |  |  |
| 58 | `MOV_REC.REC_PAR` | `1` · `2` · `9` | `receipts.installments` (identity) | direct | medium | abbreviation |  |  |
| 59 | `MOV_REC.REC_VLR` | `495859` · `1011973` · `498306` | `receipts.amount` (scale) | transform | hard | shared, units | Cents; the name does not say. |  |
| 60 | `MOV_REC.REC_DAT` | `02/01/2021` · `04/11/2023` · `19/06/2020` | `receipts.received_on` (parse_date) | transform | medium | date_format |  |  |
| 61 | `MOV_REC.REC_SIT` | `2` · `1` | `receipts.status` (map_values: 1=refunded, 2=approved) | transform | hard | codes, shared |  |  |
| 62 | `MOV_REC.REC_AUT` | `826828` · `082381` · `243863` | (sem par) | no_match | medium | decoy | Authorization code. |  |
| 63 | `MOV_REC.REC_NSU` | `gw_594223246450` · `gw_508956128902` · `gw_144088672319` | `receipts.gateway_ref` (identity) | direct | hard | synonym |  |  |

Destinos preenchidos com valor fixo: `sales.currency`.

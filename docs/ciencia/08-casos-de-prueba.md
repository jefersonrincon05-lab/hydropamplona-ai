# 8. Casos de prueba con resultados verificables

Los ejercicios analíticos adicionales de fase 1 y su correspondencia con el motor están en [pruebas científicas](../pruebas_cientificas.md).

Las pruebas automáticas están en [`tests/test_verificacion_independiente.py`](../../tests/test_verificacion_independiente.py). Cada valor se puede reproducir con calculadora.

## 8.1 Casos implementados (pasan en CI)

| Caso | Entrada | Resultado esperado | Deducción | Prueba |
| --- | --- | --- | --- | --- |
| Constante racional | C = 1, i = 1 mm/h, A = 1 km² | Q = 0,27778 m³/s | 10⁶ m²·10⁻³ m/3600 s | `test_racional_constante_de_unidades` |
| Racional | C = 0,5; i = 50; A = 0,5; P = 50 | Q = 3,4722 m³/s; lámina 25 mm; V = 12 500 m³ | 0,5·50·0,5/3,6 | `test_racional_caso_calculado_a_mano` |
| Límite de área | A = 0,79 / 0,81 km² | Dentro / fuera | 80 ha | `test_racional_marca_el_limite_de_80_ha` |
| SCS-CN contra TR-55 | 6 pares (P, CN) | Igual a la fórmula escrita aparte | Ec. 2-1 a 2-4 | `test_scs_cn_coincide_con_la_formula_tr55` |
| SCS-CN en SI y unidades inglesas | P = 127 mm, CN = 80 | S = 63,5; Ia = 12,7; Pe = 73,48 mm = 2,893 in | 4,5²/7 in | `test_scs_cn_consistencia_si_y_unidades_inglesas` |
| Casos límite | CN 70, P = 20 mm; CN 100 | Pe = 0; Pe = P | P ≤ Ia; S = 0 | `test_scs_cn_casos_limite_y_balance_de_masa` |
| Balance de masa | P de 0 a 250 mm | Ia + Fa + Pe = P | Definición | Ídem |
| Asíntota | P = 20 000 mm | Fa/S → 1 | Hipótesis SCS | `test_scs_cn_retencion_tiende_a_s_con_lluvia_grande` |
| Monotonía | P de 0 a 300; CN de 40 a 100 | Pe no decreciente; creciente en CN | | `test_scs_cn_monotono_en_lluvia_y_numero_de_curva` |
| Humedad antecedente (SWAT) | CN₂ = 75 | CN₁ = 56,863; CN₃ = 88,742 | Ec. 2:1.1.4–5 | `test_condicion_antecedente_swat` |
| No linealidad del CN compuesto | 20 % CN 98 + 80 % CN 70, P = 50 | 9,77 mm (CN ponderado) frente a 13,50 mm (subáreas) | A-03 | `test_cn_compuesto_subestima_la_escorrentia_de_subareas` |
| Factor de pico SCS | 484 ft³/s/(mi²·in) | 0,2083 m³/s/(km²·mm) | Conversión | `test_factor_de_pico_scs_en_si` |
| Pico HU SCS | A = 10 km², D = 1 h, Tc = 2 h | Tp = 1,7 h; Qp = 0,208·10·Pe/1,7 | | `test_pico_del_hidrograma_unitario_scs` |
| Lluvia uniforme | 3 estaciones de 33 mm | Aritmético = Thiessen = isoyetas = 33 | | `test_lluvia_uniforme_coincide_en_los_tres_metodos` |
| Pesos de Thiessen | 2 estaciones simétricas | 0,5 / 0,5, independientes de P | Geometría | `test_thiessen_pesos_dependen_solo_de_la_geometria` |
| Estación lejana | Estación a 0,5° | Peso 0 | Voronoi | `test_thiessen_estacion_exterior_lejana_no_aporta` |
| Rango de isoyetas | P de 12 a 47 mm | 12 ≤ P̄ ≤ 47; Σ pesos = 1 | IDW convexo | `test_isoyetas_quedan_dentro_del_rango_observado` |
| Pendiente de un plano | z = 500 − 0,1x | 5,7106° | atan(0,1) | `test_pendiente_de_un_plano_inclinado` |
| Valle en V | 9×9, salida al sur | 81 celdas (la fila de borde drena lateralmente) | Conservación | `test_valle_en_v_conserva_todas_las_celdas_en_la_salida` |
| Depresión espuria | Plano de 10×5 con un pozo de 5 m | ≥ 10 celdas en la cuenca de (2, 9) | Barnes et al. (2014) | `test_depresion_espuria_no_debe_truncar_la_cuenca` (pasa desde la corrección de A-01) |
| Relleno de un cuenco | 5×5, anillo a 10 m, desborde a 7 m, interior a 5 m y fondo a 2 m | Interior en 7 m + ε; volumen 8·2 + 1·5 = 21 m·celda | Barnes et al. (2014) | `test_relleno_cuenco_calculado_a_mano` |
| Relleno frente a referencia independiente | 4 grillas aleatorias de 9×11 con NoData | Igual a Planchon y Darboux (2001) sin ε, a 10⁻⁹ m; vecino estrictamente más bajo en toda celda interior | Planchon y Darboux (2001) | `test_relleno_coincide_con_referencia_independiente` |
| Meseta con una salida | 7×7, meseta a 50 m, borde a 60 m, salida a 40 m | Sin acondicionar < 25 celdas; acondicionado, 49 | Barnes et al. (2014) | `test_meseta_drena_hacia_su_unica_salida` |
| Sin sumideros interiores | Grilla aleatoria de 15×13 con hueco NoData | Salidas solo en el borde o junto a NoData | Invariante | `test_acumulacion_conserva_celdas_y_no_deja_sumideros_interiores` |
| Quema de cauce | Plano hacia el sur, línea diagonal quemada 5 m | La cuenca en el extremo crece por encima de una columna (10 celdas) | Lindsay (2016) | `test_quema_de_cauce_desvia_la_red_hacia_la_linea` |
| Promedio de bloques | 3×3 con NoData, bloques de 2×2 | [[3, 15], [8, NaN]] | Cálculo a mano | `test_promedio_de_bloques_calculado_a_mano` |
| Malla 3D georreferenciada | Plano de 6×9 | Afín, elevaciones y lon/lat → x/y con error < 1 cm | Invariante | `test_malla_3d_conserva_georreferencia_y_elevaciones` |
| Red D8 de la malla | Plano de 40×40 hacia el este | 40·28 tramos de 30 m con área ≥ 0,01 km² | Cálculo a mano | `test_red_d8_de_la_malla_une_celdas_vecinas_sobre_el_umbral` |

## 8.2 Casos propuestos para los módulos nuevos

### Tiempo de concentración
- **Kirpich:** L = 1000 m, S = 0,05 → tc = 0,0195·1000^0,77·0,05^−0,385 = 0,0195·204,2·3,169 = 12,62 min. Calcular el valor exacto en la prueba.
- **Coherencia de unidades:** el mismo caso en pies con la constante 0,0078 debe dar el mismo tc (±0,5 %).

### Green-Ampt
- **Encharcamiento:** K = 10 mm/h, ψ = 110 mm, Δθ = 0,3 e i = 40 mm/h dan Fp = 10·110·0,3/(40 − 10) = 11 mm y tp = 11/40 h = 16,5 min.
- **Balance:** Σ exceso + F = Σ i·Δt con error < 10⁻⁹.
- **Límite:** cuando t → ∞, f → K.

### Horton
- f₀ = 75, f_c = 10 mm/h, k = 2 h⁻¹, t = 1 h → F = 10 + (65/2)(1 − e⁻²) = 10 + 32,5·0,8647 = 38,10 mm.

### Hietograma de bloques alternos
- La suma de los bloques coincide con i(D)·D. El bloque máximo queda en el centro (o en el índice indicado).

### Convolución
- **Volumen:** Σ Q·Δt = 1000·A·Σ Pe (error relativo < 10⁻¹²).
- **Linealidad:** duplicar Pe duplica Q.
- **Delta de exceso:** reproduce U.

### Onda cinemática sobre un plano (solución analítica)
- **Plano:** L = 100 m, S = 0,01, n = 0,02, r = 50 mm/h constante.
- **Equilibrio:** a la salida, q = r·L = 1,389·10⁻³ m²/s.
- **Tiempo de equilibrio:** $t_e = \left(\dfrac{L\,n}{\sqrt S\,r^{2/3}}\right)^{3/5}$ en unidades SI. Hay que verificar la expresión exacta en la fuente antes de fijar el valor de la prueba.

### Acondicionamiento del DEM
- Tras priority-flood: 0 depresiones interiores; ningún z' < z; z' − z ≤ profundidad del pozo + ε·N.
- Sobre `data/pamplona-dem.tif`: el área contribuyente máxima pasa de 15,7 km² a ≈ 351 km² (referencia de esta auditoría).

## 8.3 Validación con información de Pamplona (cuando haya datos)
- **Delimitación de la cuenca del Pamplonita** en una salida definida: comparar con la subzona IDEAM 1601 y con la red IGAC (diferencia de área esperada ≤ 5–10 %, según la escala) **[criterio propuesto]**.
- **Thiessen con estaciones reales:** reproducir a mano un evento DHIME con las tres estaciones.

## 8.4 Batería obligatoria para un solucionador 2D
1. **Lago en reposo** sobre fondo irregular: velocidad nula (≤ 10⁻¹⁰ m/s) tras N pasos (*well-balanced*).
2. **Rotura de presa 1D sobre fondo seco:** solución de Ritter, con h y u frente a la solución analítica (norma L1).
3. **Rotura sobre fondo mojado:** solución de Stoker.
4. **Lluvia sobre un plano inclinado:** onda cinemática analítica en la fase de ascenso.
5. **Conservación de masa:** error relativo < 10⁻⁶ en un dominio cerrado con lluvia.
6. **Convergencia:** refinar Δx a la mitad debe reducir el error según el orden del esquema.
7. **Simetría:** un dominio simétrico debe dar una solución simétrica.

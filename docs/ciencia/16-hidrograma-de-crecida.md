# 16 · Hidrograma de crecida, tiempo de concentración y tormenta de diseño

Módulo: `backend/hydrograph.py`. Endpoints: `POST /api/hidrograma` y `POST /api/tiempo-concentracion`.
Pruebas: `tests/test_hidrograma.py`, con verificaciones calculadas a mano.

Este módulo es nuevo. No cambia ninguna ecuación existente (SCS-CN, método racional,
triangular, D8). Usa `scs_cn_event` para calcular el exceso incremental.

## 1. Tiempo de concentración

Fórmulas (L = longitud del cauce principal, H = desnivel, S = H/L):

| Método | Ecuación | Unidades |
|---|---|---|
| Kirpich (1940) | Tc = 0,0195·L^0,77·S^−0,385 | Tc en min, L en m |
| Témez | Tc = 0,3·(L/S^0,25)^0,76 | Tc en h, L en km |
| California (Culverts Practice) | Tc = (0,87075·L³/H)^0,385 | Tc en h, L en km, H en m |
| NRCS (retardo) | tlag = L^0,8·(S′+1)^0,7 / (1900·Y^0,5); Tc = tlag/0,6 | L en ft, S′ = 1000/CN − 10, Y en % |

La interfaz muestra la dispersión entre métodos y avisa cuando supera el 60 %.
Los valores de L y H que aparecen por defecto (1,5 km y 150 m) son solo ejemplos,
no una medición de una cuenca de Pamplona.

## 2. Tormenta de diseño

- **Bloque uniforme**: la intensidad i es constante durante la duración D.
- **Bloques alternos** a partir de una curva IDF de la forma i = K·T^m/(t+c)^n.
  El bloque más intenso va en la posición elegida (0,5 = centro). Los demás se
  alternan a su alrededor. El paso recomendado es Δt ≈ 0,133·Tc.

**Los coeficientes IDF por defecto (K 1200, m 0,18, c 12, n 0,78) son de ejemplo.**
No corresponden a ninguna estación. Para un diseño real hay que reemplazarlos por
la curva IDF del IDEAM de la estación representativa.

## 3. Hidrograma unitario adimensional NRCS y convolución

- Usa la tabla 16-1 de NEH 630, cap. 16 (33 ordenadas, curvilínea).
- tlag = 0,6·Tc; tp = Δt/2 + tlag; qp = 0,208·A/tp (A en km², tp en h, qp en m³/s por mm).
- Las ordenadas se normalizan para que el volumen del hidrograma unitario sea exactamente 1 mm sobre A.
- El exceso incremental de cada intervalo es la diferencia del SCS-CN acumulado: ΔQ_k = Q(P_k) − Q(P_k−1).
- El hidrograma de crecida es la convolución discreta Q_n = Σ ΔQ_k·U_(n−k+1).
  Se verifica que el volumen escurrido sea igual a la lámina SCS·A (error < 0,5 %).

El pico por convolución puede ser distinto del pico del hidrograma triangular de
un solo bloque. Esto es esperable: el triangular aplica todo el exceso en un único
pulso de duración D, mientras que la convolución reparte el exceso en el tiempo.
Los volúmenes de ambos coinciden.

## 4. Método racional con factor de frecuencia

Con IDF, el método racional usa i(Tc). Se aplica el factor Cf de HEC-22 y el
producto C·Cf se limita a 1:

| T (años) | Cf |
|---|---|
| ≤ 10 | 1,00 |
| 25 | 1,10 |
| 50 | 1,20 |
| 100 | 1,25 |

## 5. Alcance

- Esto es hidrología de evento a la salida de la cuenca. No es un modelo hidráulico,
  no calcula profundidades de inundación y no sustituye a HEC-HMS / HEC-RAS.
- Las partículas y animaciones del relieve 3D y del mapa 2D son **ilustrativas**:
  siguen la red D8 y la velocidad TR-55, pero no representan caudales medidos.

## Referencias

- USDA-NRCS (2007). *National Engineering Handbook*, Part 630, cap. 15 y 16.
- Kirpich, Z. P. (1940). Time of concentration of small agricultural watersheds. *Civil Engineering* 10(6).
- Témez, J. R. (1978). *Cálculo hidrometeorológico de caudales máximos en pequeñas cuencas naturales*. MOPU.
- FHWA (2009). *HEC-22 Urban Drainage Design Manual*, 3.ª ed.
- Chow, V. T., Maidment, D. R., Mays, L. W. (1988). *Applied Hydrology*, cap. 14–15.

## Hietograma sintético triangular (Yen y Chow, 1980)

Tercera distribución temporal de la tormenta, junto al bloque uniforme y los bloques alternos (`storm_shape: "triangular"` en `/api/hidrograma`, `design.mode = "triangular"` en la interfaz y la exportación). Módulo `backend/hyetograph.py`; no modifica `design_hyetograph`.

- Pico h = 2P/Td en ta = r·Td; recesión tb = Td − ta. r es el coeficiente de avance (control «Posición del pico»).
- Cada bloque es la integral exacta del triángulo en su intervalo: F(t) = P·t²/(ta·Td) para t ≤ ta y F(t) = P − P·(Td − t)²/((Td − ta)·Td) para t > ta. La suma de los bloques es P.
- Caso a mano: P = 40 mm, Td = 60 min, r = 0,5 → F(15) = 5 mm, F(30) = 20 mm, F(45) = 35 mm (`tests/test_hietograma_triangular.py`).
- Con la misma P, la lámina escurrida SCS-CN es la misma que con el bloque uniforme, pero el pico del hidrograma es mayor.

Referencias: Yen, B. C. y Chow, V. T. (1980). Design hyetographs for small drainage structures. *J. Hydraulics Div., ASCE*, 106(6), 1055–1076. Chow, Maidment y Mays (1988), §14.4.

## Curva IDF en la interfaz

El panel de tormenta dibuja i(t) = K·T^m/(t + c)^n para T = 2 a 100 años con los coeficientes ingresados, marca i(Tc) e i(D), y muestra la ecuación sustituida y P(D) = i(D)·D. Los coeficientes iniciales son de ejemplo: no son la IDF del IDEAM.

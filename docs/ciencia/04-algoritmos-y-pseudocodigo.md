# 4. Algoritmos y pseudocódigo

El pseudocódigo es independiente del lenguaje. Las unidades se escriben en los nombres de las variables. Cada algoritmo indica la prueba que debe superar ([08](08-casos-de-prueba.md)).

## 4.1 Acondicionamiento del DEM: priority-flood con ε (Barnes, Lehman y Mulla, 2014)

```
entrada: z[r,c] en m (NaN = sin datos), ε = 1e-4 m
salida:  z' sin depresiones interiores; toda celda válida drena al borde o a NoData

abierta ← cola de prioridad mínima por z
cerrada[r,c] ← falso
para cada celda válida en el borde de la grilla o contigua a NoData:
    insertar (z[r,c], r, c) en abierta; cerrada[r,c] ← verdadero
mientras abierta no esté vacía:
    (zc, r, c) ← extraer mínimo
    para cada vecino (rr,cc) de los 8, válido y no cerrado:
        cerrada[rr,cc] ← verdadero
        z'[rr,cc] ← max(z[rr,cc], zc + ε)      # rellena y garantiza pendiente positiva
        insertar (z'[rr,cc], rr, cc)
reportar: celdas con z' > z, max(z' − z), volumen rellenado
```

- **Complejidad:** O(N log N).
- **Variante con menos alteración:** *breaching* de mínimo costo (Lindsay, 2016).
- **Alternativa sin ε:** relleno plano y resolución de planos con Barnes, Lehman y Mulla (2014b).
- **Prueba:** `test_depresion_espuria_no_debe_truncar_la_cuenca` y cero depresiones interiores tras el relleno.

## 4.2 D8 y acumulación

```
para cada celda válida i:
    dir[i] ← argmax_k (z[i] − z[k]) / d_k   sobre vecinos válidos con z[k] < z[i]
    si no hay vecino más bajo: dir[i] ← salida (borde/NoData) o sumidero
orden ← celdas válidas ordenadas por z descendente     # orden topológico del grafo
a[i] ← w[i] para todo i       # w = 1 celda, área, o lámina de exceso
para i en orden:
    si dir[i] apunta a j: a[j] ← a[j] + a[i]
```

- **Invariante:** Σ a en las salidas = Σ w de las celdas válidas (conservación).
- **Prueba:** valle en V, donde la salida recibe todas las celdas.

## 4.3 MFD (Freeman, 1991)

```
para i en orden descendente de z:
    S ← {k vecino con z[k] < z[i]}
    pesos_k ← (tanβ_k)^p · L_k, con p = 1,1; L_k = 0,5Δ (cardinal), 0,354Δ (diagonal)
    para k en S: a[k] += a[i] · pesos_k / Σ pesos
```

Los factores L de Quinn et al. (1991) son longitudes de contorno; verificar los valores en la fuente antes de fijarlos.

## 4.4 Delimitación desde una salida

```
salida ← celda de máxima acumulación a menos de R metros del punto indicado   # snap
cuenca ← BFS sobre el grafo inverso de dir desde la salida
área_km2 ← |cuenca| · |det(T)| / 1e6
advertir si cuenca toca el borde o NoData
```

## 4.5 Hietograma de bloques alternos (Chow et al., 1988, §14.4)

```
entrada: curva IDF i(d, T) en mm/h, duración total D, paso Δt
para k = 1..n (n = D/Δt):
    P_acum[k] ← i(kΔt, T) · kΔt                 # mm
    ΔP[k] ← P_acum[k] − P_acum[k−1]
ordenar ΔP de mayor a menor y colocarlas alternando a izquierda y derecha del bloque central
```

- **Validación:** Σ ΔP = i(D, T)·D.
- **Requisito:** que la IDF exista para la estación y su origen esté documentado.

## 4.6 Escorrentía SCS-CN incremental y convolución con el hidrograma unitario

```
P_acum[k] ← Σ_{m≤k} P[m]
Pe_acum[k] ← scs(P_acum[k], CN)            # ecuación 7 de 02
Pe[k] ← Pe_acum[k] − Pe_acum[k−1]          # mm en el intervalo k
U ← hidrograma unitario adimensional SCS escalado:
    Tp = Δt/2 + 0,6·Tc ; qp = 0,208·A/Tp ; U(t) = qp · tabla(t/Tp)
    normalizar U para que Σ U·Δt·3600 = 1000·A (m³ por mm)
Q[n] ← Σ_m Pe[m] · U[n−m+1]
```

- **Comprobación de volumen:** Σ Q·Δt·3600 = 1000·A·Σ Pe.
- **Paso:** Δt ≤ 0,133 Tc **[verificar]**.

## 4.7 Green-Ampt con lluvia variable (Mein y Larson, 1973)

```
F ← 0; encharcado ← falso
para cada paso Δt con intensidad i:
    si F > 0: fcap ← K·(1 + ψΔθ / F) en otro caso fcap ← ∞
    si i ≤ fcap y no encharcado:
        F_nuevo ← F + iΔt; verificar si cruza el encharcamiento dentro del paso
    en otro caso:
        resolver F_nuevo − F − ψΔθ·ln((ψΔθ + F_nuevo)/(ψΔθ + F)) = KΔt   (Newton)
        encharcado ← verdadero
    exceso ← iΔt − (F_nuevo − F); F ← F_nuevo
```

- **Prueba:** con i constante > K, el encharcamiento coincide con tp = Kψ Δθ /(i(i − K)).
- **Balance:** Σ exceso + F = Σ iΔt.

## 4.8 Tránsito distribuido con onda cinemática sobre D8 (ladera y red)

```
para cada paso Δt (CFL: Δt ≤ min Δx_i / c_i):
    para cada celda i en orden topológico descendente:
        entrada ← Σ q_j de las celdas que drenan a i
        h_i ← h_i + Δt·(r_i + (entrada − q_i)/A_celda)
        q_i ← ancho·(√S_i / n_i)·h_i^{5/3}         # m³/s
    registrar Q en la salida y el tiempo de llegada (primer instante con h > umbral)
```

Es el «nivel 2» de la arquitectura ([07](07-arquitectura-cientifica.md)). Da tiempos de llegada e hidrogramas en laderas empinadas. No da remansos ni la extensión de la inundación en zonas planas.

## 4.9 Aguas someras 2D, aproximación inercial local (Bates et al., 2010; de Almeida et al., 2012)

```
mientras t < t_fin:
    Δt ← α·Δx / sqrt(g·max(h))                         # α ≈ 0,7
    para cada cara (i→j):
        η_i, η_j ← z_i + h_i, z_j + h_j
        h_f ← max(η_i, η_j) − max(z_i, z_j)            # profundidad de flujo en la cara
        si h_f ≤ h_min: q_f ← 0; continuar
        q_f ← (q_f − g·h_f·Δt·(η_j − η_i)/Δx) / (1 + g·Δt·n²·|q_f| / h_f^{7/3})
    para cada celda: h ← h + Δt·(r − div(q))
    h ← max(h, 0) y registrar la masa recortada (debe ser ~0)
    acumular el balance de masa
```

Riesgo en pendientes fuertes y con Fr > 1 (de Almeida y Bates, 2013). Hay que limitar Fr o usar un esquema de Godunov.

## 4.10 Volúmenes finitos de Godunov con HLL (Toro, 2001)

```
reconstrucción hidrostática en cada cara (Audusse et al., 2004)
F* ← HLL(U_L, U_R) con s_L = min(u_L − √(g h_L), u* − √(g h*)), s_R = ...
U_i ← U_i − Δt/Δx·(F*_{i+1/2} − F*_{i−1/2}) + Δt·S_i(fricción semi-implícita)
```

## 4.11 Ajuste de curvas IDF por Gumbel (momentos)

```
para cada duración d: x ← máximos anuales de intensidad (mm/h), n ≥ 15–20 años recomendado
    α ← √6·s/π ; u ← x̄ − 0,5772·α
    i(d, T) ← u − α·ln(−ln(1 − 1/T))
ajustar i = k·T^m / (d + c)^e por mínimos cuadrados no lineales
reportar intervalos de confianza (bootstrap) y bondad de ajuste
```

## 4.12 Balance de masa de una simulación

```
V_lluvia = Σ_t Σ_i r_i·A_i·Δt
V_inf    = Σ_t Σ_i f_i·A_i·Δt
V_sal    = Σ_t Σ_bordes q·Δt
ΔV_sup   = Σ_i h_i(t_fin)·A_i − Σ_i h_i(0)·A_i
ε = (V_lluvia − V_inf − V_sal − ΔV_sup) / V_lluvia     → reportar siempre
```

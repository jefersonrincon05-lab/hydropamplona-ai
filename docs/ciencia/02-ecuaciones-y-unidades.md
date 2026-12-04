# 2. Ecuaciones y unidades

Notación: P es la lámina de lluvia (mm), i la intensidad (mm/h), A el área (km² salvo indicación), Q el caudal (m³/s), h la profundidad (m), V la velocidad (m/s), g = 9,81 m/s², n el coeficiente de Manning (s/m^{1/3}) y S la pendiente (m/m). La columna «Estado» indica si la plataforma ya implementa el método (`main`, commit `ddef556`).

| N.º | Método | Estado |
| --- | --- | --- |
| 1–4 | Aritmético, Thiessen, isoyetas, IDW | Implementado y verificado |
| 5 | Kriging | No implementado |
| 6–7 | Racional, SCS-CN | Implementado y verificado (A-03, A-05) |
| 8–9 | Horton, Green-Ampt | No implementado |
| 10 | Tiempo de concentración | No implementado (entrada libre) |
| 11 | Hidrograma unitario SCS | Solo el pico de un bloque (A-04) |
| 12 | Convolución | No implementado |
| 13–19 | Manning, continuidad, cantidad de movimiento, Saint-Venant, aguas someras 2D, onda cinemática y difusiva | No implementado |
| 20–22 | D8, acumulación, delimitación | Implementado (A-01). D∞ y MFD no |
| 23–25 | Volúmenes finitos, CFL, conservación de masa | No implementado |

## 1. Promedio aritmético

$$\bar P = \frac{1}{N}\sum_{i=1}^{N} P_i \qquad [\text{mm}]$$

## 2. Polígonos de Thiessen (Voronoi)

$$\bar P = \frac{\sum_i P_i A_i}{\sum_i A_i}, \qquad A_i = \text{área}(V_i \cap \Omega)$$

$V_i = \{x : \lVert x - x_i\rVert \le \lVert x - x_j\rVert\ \forall j\}$ es la celda de Voronoi de la estación i y Ω la cuenca. Las distancias se calculan en una proyección métrica, nunca en grados. Comprobaciones: $\sum A_i = A_\Omega$ y $\sum w_i = 1$.

## 3. Isoyetas

$$\bar P = \frac{\sum_k \tfrac{1}{2}(P_k + P_{k+1})\,A_{k,k+1}}{\sum_k A_{k,k+1}}$$

$A_{k,k+1}$ es el área de la cuenca entre las isoyetas $P_k$ y $P_{k+1}$. Las isoyetas pueden trazarse a mano, considerando la orografía, o interpolarse (IDW o kriging). Si se interpolan, el resultado hereda el método de interpolación.

## 4. Interpolación IDW (Shepard, 1968)

$$\hat P(x_0) = \frac{\sum_i w_i P_i}{\sum_i w_i}, \qquad w_i = d(x_0, x_i)^{-p}$$

El exponente habitual es p = 2. Si $d \to 0$, $\hat P = P_i$. La estimación queda acotada por $[\min P_i, \max P_i]$: no extrapola máximos orográficos.

## 5. Kriging ordinario (Matheron, 1963)

$$\hat Z(x_0) = \sum_i \lambda_i Z(x_i), \qquad \sum_i \lambda_i = 1$$

Sistema con el multiplicador de Lagrange μ:

$$\sum_j \lambda_j\,\gamma(x_i - x_j) + \mu = \gamma(x_i - x_0)\quad \forall i, \qquad \sigma_K^2 = \sum_i \lambda_i\,\gamma(x_i - x_0) + \mu$$

γ(h) es el semivariograma, ajustado a un modelo esférico, exponencial o gaussiano con pepita, meseta y alcance. **Kriging con deriva externa (KED):** añade la restricción $\sum_i \lambda_i\,y(x_i) = y(x_0)$ con una covariable y, como la elevación o la lluvia satelital (Goovaerts, 2000). Unidades: las de Z (mm) y σ² en mm². Aporta la varianza de estimación, que IDW no da.

## 6. Método racional

$$Q_p = \frac{C\,i\,A}{3{,}6} = 0{,}27778\,C\,i\,A \qquad [\text{m}^3/\text{s};\ i\ \text{mm/h};\ A\ \text{km}^2]$$

Equivalente a $Q = 2{,}778\times10^{-3}\,C\,i\,A$ con A en ha. La intensidad i corresponde a una duración igual a Tc y a un período de retorno T. C es adimensional, entre 0 y 1. Coeficiente compuesto: $C = \sum_j C_j A_j / A$, válido porque Q es lineal en C.

## 7. SCS-CN (USDA SCS, 1986, TR-55, cap. 2)

$$S = \frac{25400}{CN} - 254\ [\text{mm}], \qquad I_a = \lambda S$$

$$P_e = \begin{cases}\dfrac{(P - I_a)^2}{P - I_a + S} & P > I_a\\[4pt] 0 & P \le I_a\end{cases}$$

- λ = 0,2 en TR-55. Woodward et al. (2003) proponen λ = 0,05 con un CN reajustado. No se mezcla un λ con CN tabulados para el otro.
- Retención posterior $F_a = P - I_a - P_e$. Cuando $P \to \infty$, $F_a \to S$.
- Volumen $V = 1000\,P_e\,A$ (m³).
- Humedad antecedente, según SWAT (Neitsch et al., 2011, ec. 2:1.1.4–2:1.1.5):

$$CN_1 = CN_2 - \frac{20\,(100 - CN_2)}{100 - CN_2 + \exp[2{,}533 - 0{,}0636\,(100 - CN_2)]}, \qquad CN_3 = CN_2\,\exp[0{,}00673\,(100 - CN_2)]$$

- **No linealidad:** $P_e(\bar{CN}) \ne \overline{P_e(CN)}$. Para coberturas heterogéneas se calcula Pe por subárea (hallazgo A-03).
- Pe acumulado en el tiempo: se aplica la ecuación a P(t) acumulada y se diferencia para obtener el exceso incremental.

## 8. Infiltración de Horton (1940)

$$f(t) = f_c + (f_0 - f_c)\,e^{-k t}, \qquad F(t) = f_c t + \frac{f_0 - f_c}{k}\left(1 - e^{-kt}\right)$$

f₀ y f_c en mm/h, k en h⁻¹. Supone que la intensidad supera la capacidad de infiltración durante todo el evento. Con lluvia variable se usa la forma de tiempo compresionado (*time compression*), como en SWMM.

## 9. Infiltración de Green-Ampt (1911), con lluvia según Mein y Larson (1973)

$$f = K\left(1 + \frac{\psi\,\Delta\theta}{F}\right), \qquad K t = F - \psi\,\Delta\theta\,\ln\!\left(1 + \frac{F}{\psi\,\Delta\theta}\right)$$

K es la conductividad hidráulica saturada efectiva (mm/h), ψ la succión en el frente húmedo (mm), $\Delta\theta = \theta_s - \theta_i$ el déficit de humedad (adimensional) y F la infiltración acumulada (mm). La ecuación es implícita en F y se resuelve con Newton-Raphson. Con lluvia constante i > K, el encharcamiento ocurre en:

$$F_p = \frac{K\,\psi\,\Delta\theta}{i - K}, \qquad t_p = \frac{F_p}{i}$$

Después de tp, F(t) se obtiene de la forma implícita con el origen desplazado. Rawls, Brakensiek y Miller (1983) tabulan K, ψ y porosidad por clase textural.

## 10. Tiempo de concentración

| Fórmula | Expresión | Unidades |
| --- | --- | --- |
| Kirpich (1940) | $t_c = 0{,}0195\,L^{0{,}77}\,S^{-0{,}385}$ | tc en min, L en m, S en m/m |
| Témez | $t_c = 0{,}3\,\left(L/S^{0{,}25}\right)^{0{,}76}$ | tc en h, L en km, S en m/m |
| California (Culverts Practice, 1942) | $t_c = \left(0{,}87\,L^3/H\right)^{0{,}385}$ | tc en h, L en km, H desnivel en m |
| Giandotti | $t_c = \dfrac{4\sqrt{A} + 1{,}5\,L}{0{,}8\sqrt{H_m}}$ | tc en h, A en km², L en km, Hm altura media sobre la salida en m |
| Retardo SCS (NEH 630 cap. 15) | $t_{lag} = \dfrac{l^{0{,}8}(S'+1)^{0{,}7}}{1900\sqrt{Y}}$, $t_c = t_{lag}/0{,}6$ | t en h, l en ft, S' = 1000/CN − 10 en in, Y pendiente media en % |
| Velocidades (TR-55 cap. 3) | $t_c = \sum L_j / V_j$ | Tramos de ladera, flujo concentrado y cauce |

Flujo laminar en ladera según TR-55, en unidades originales:

$$T_t = \frac{0{,}007\,(nL)^{0{,}8}}{P_2^{0{,}5}\,s^{0{,}4}}$$

con Tt en h, L ≤ 100 ft, P₂ lluvia de 24 h y T = 2 años en in, y s en ft/ft. Las fórmulas empíricas se convierten de unidades con cuidado: las constantes dependen de ellas.

## 11. Hidrograma unitario SCS (NEH 630, cap. 16)

$$T_p = \frac{D}{2} + t_{lag}, \quad t_{lag} \approx 0{,}6\,T_c, \qquad q_p = \frac{0{,}208\,A}{T_p}\ \left[\frac{\text{m}^3/\text{s}}{\text{mm}}\right]\ (A\ \text{km}^2,\ T_p\ \text{h})$$

El 0,208 corresponde a 484 en unidades inglesas (factor de pico estándar, con 3/8 del volumen antes del pico). La forma se toma del hidrograma adimensional tabulado q/qp frente a t/Tp, o de su aproximación triangular con base 2,67 Tp.

## 12. Convolución discreta

$$Q_n = \sum_{m=1}^{\min(n, M)} P_{e,m}\,U_{n-m+1}$$

$P_{e,m}$ es el exceso del intervalo m (mm) y U la ordenada del hidrograma unitario de duración Δt (m³/s por mm). Se conserva el volumen: $\sum_n Q_n\,\Delta t = 1000\,A\,\sum_m P_{e,m}$.

## 13. Manning

$$V = \frac{1}{n}\,R_h^{2/3}\,S_f^{1/2}, \qquad Q = V A_m, \qquad R_h = \frac{A_m}{P_m}$$

En SI, n en s/m^{1/3}. En unidades inglesas se multiplica por 1,486. Am es el área mojada y Pm el perímetro mojado. Para flujo laminar en lámina ancha, $R_h \approx h$ y $q = h^{5/3} S^{1/2}/n$ (m²/s).

## 14. Continuidad

1D: $\dfrac{\partial A}{\partial t} + \dfrac{\partial Q}{\partial x} = q_l$. 2D, con exceso de lluvia r (m/s):

$$\frac{\partial h}{\partial t} + \frac{\partial q_x}{\partial x} + \frac{\partial q_y}{\partial y} = r$$

## 15. Conservación de la cantidad de movimiento

1D:

$$\frac{\partial Q}{\partial t} + \frac{\partial}{\partial x}\!\left(\frac{Q^2}{A}\right) + g A \frac{\partial h}{\partial x} = g A\,(S_0 - S_f)$$

con $S_f = n^2 Q\lvert Q\rvert / (A^2 R_h^{4/3})$.

## 16. Ecuaciones de Saint-Venant (1D)

Son el sistema formado por las ecuaciones 14 y 15. Sus hipótesis son: presión hidrostática, pendiente pequeña, velocidad uniforme en la sección, fricción como en flujo permanente y densidad constante.

## 17. Aguas someras 2D (forma conservativa)

$$\frac{\partial \mathbf U}{\partial t} + \frac{\partial \mathbf F}{\partial x} + \frac{\partial \mathbf G}{\partial y} = \mathbf S$$

$$\mathbf U = \begin{pmatrix}h\\ q_x\\ q_y\end{pmatrix},\ \mathbf F = \begin{pmatrix}q_x\\ q_x^2/h + \tfrac12 g h^2\\ q_x q_y/h\end{pmatrix},\ \mathbf G = \begin{pmatrix}q_y\\ q_x q_y/h\\ q_y^2/h + \tfrac12 g h^2\end{pmatrix},\ \mathbf S = \begin{pmatrix}r\\ -g h\,\partial_x z_b - \dfrac{g n^2 q_x\lvert\mathbf q\rvert}{h^{7/3}}\\ -g h\,\partial_y z_b - \dfrac{g n^2 q_y\lvert\mathbf q\rvert}{h^{7/3}}\end{pmatrix}$$

**Aproximación inercial local** (Bates et al., 2010; de Almeida et al., 2012), usada por LISFLOOD-FP y Landlab OverlandFlow. Desprecia la advección y discretiza de forma semi-implícita la fricción:

$$q^{t+\Delta t} = \frac{q^t - g\,h\,\Delta t\,\partial_x(h + z_b)}{1 + g\,\Delta t\,n^2\lvert q^t\rvert / h^{7/3}}$$

## 18. Onda cinemática

$S_f = S_0$, con continuidad:

$$\frac{\partial h}{\partial t} + \frac{\partial q}{\partial x} = r, \qquad q = \alpha h^m,\ \alpha = \frac{S_0^{1/2}}{n},\ m = \frac53$$

Celeridad $c = dq/dh = m\,\alpha\,h^{m-1}$ (Lighthill y Whitham, 1955).

## 19. Onda difusiva

$S_f = S_0 - \partial h/\partial x$, es decir, se desprecian los términos de inercia y se conserva el gradiente de presión:

$$q = -\frac{h^{5/3}}{n}\,\frac{\nabla(h + z_b)}{\lvert\nabla(h + z_b)\rvert^{1/2}}$$

Representa remansos y almacenamiento, pero no ondas dinámicas ni flujo supercrítico con resaltos.

## 20. Direcciones de flujo

- **D8** (O'Callaghan y Mark, 1984): toda la celda drena al vecino de máxima pendiente $\max_k (z_0 - z_k)/d_k$, con $d_k = \Delta$ o $\sqrt2\,\Delta$.
- **D∞** (Tarboton, 1997): dirección continua sobre 8 facetas triangulares; el flujo se reparte entre los dos vecinos que encierran el ángulo.
- **MFD** (Quinn et al., 1991; Freeman, 1991): reparto entre todos los vecinos más bajos, $f_k = \dfrac{(\tan\beta_k)^p\,L_k}{\sum_j (\tan\beta_j)^p\,L_j}$, con p ≈ 1,1 en Freeman.

## 21. Acumulación de flujo

$$a_i = w_i + \sum_{j \in \text{arriba}(i)} f_{j\to i}\,a_j$$

$w_i$ es el peso propio: 1 celda, el área de la celda o una lámina de exceso. Área contribuyente $= a_i\,\Delta x\,\Delta y$. Con pesos de exceso (mm), la acumulación da el volumen de escorrentía en estado estacionario, no un caudal transitorio.

## 22. Delimitación de cuencas

La cuenca es el conjunto de celdas cuyo camino de flujo pasa por la salida. Se obtiene con una búsqueda inversa sobre el grafo de direcciones. Requiere un DEM acondicionado (A-01) y el ajuste de la salida a la celda de máxima acumulación en un radio dado (*snap to pour point*).

## 23. Volúmenes finitos

$$\mathbf U_i^{n+1} = \mathbf U_i^n - \frac{\Delta t}{\lvert\Omega_i\rvert}\sum_{f \in \partial\Omega_i} \mathbf F_f^*\cdot\mathbf n_f\,\ell_f + \Delta t\,\mathbf S_i$$

$\mathbf F^*$ es un flujo numérico (Roe, HLL, HLLC) evaluado en cada cara con una reconstrucción hidrostática que preserva el reposo sobre fondo irregular (Audusse et al., 2004) y trata los frentes seco/mojado (Toro, 2001). Es conservativo por construcción.

## 24. Condición de Courant-Friedrichs-Lewy (1928)

$$\Delta t \le C_r\,\min_i \frac{\Delta x_i}{\lvert u_i\rvert + \sqrt{g\,h_i}}, \qquad C_r \le 1$$

Para esquemas explícitos se usa típicamente Cr ≈ 0,7–0,9. En la aproximación inercial: $\Delta t = \alpha\,\Delta x/\sqrt{g\,h_{max}}$, con α ≈ 0,2–0,7 (Bates et al., 2010).

## 25. Conservación de masa en modelos distribuidos

$$\varepsilon_{rel} = \frac{\left(V_{lluvia} - V_{infiltrado} - V_{salida} - \Delta V_{superficie} - \Delta V_{red}\right)}{V_{lluvia}}$$

Se reporta en cada simulación. Un esquema en volúmenes finitos debe dar $\lvert\varepsilon_{rel}\rvert$ del orden del redondeo (< 10⁻⁶). Los esquemas con umbrales de profundidad mínima o con recortes de h negativos crean o destruyen masa, y eso debe contabilizarse.

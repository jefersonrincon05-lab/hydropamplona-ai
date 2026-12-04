# Ecuaciones y unidades implementadas

Este documento complementa el [formulario de la base científica](ciencia/02-ecuaciones-y-unidades.md) con las convenciones ejecutables de la fase 1.

## Conversión y balance

Para una lámina $P$ en mm y un área $A$ en km², $V=1000PA$ m³. La conversión inversa es $P=V/(1000A)$ con $A>0$. La constante sigue de $10^{-3}\,\mathrm{m/mm}\cdot10^6\,\mathrm{m^2/km^2}$. Para una tasa, 1 h = 3600 s. [Implementación](../backend/hydro_units.py)

Todos los términos del balance son volúmenes en m³ del mismo intervalo y unidad espacial. Sea $P_v$ el volumen de lluvia, $I$ la entrada externa, $F$ la infiltración, $E$ la evaporación, $Q$ la salida, $L$ las demás pérdidas y $\Delta V=V_f-V_i$ el cambio de almacenamiento. Se evalúa:

$$
B_+=P_v+I+\max(0,-\Delta V),\qquad
B_-=F+E+Q+L+\max(0,\Delta V)
$$

El residuo firmado es $R=B_+-B_-$. El error absoluto es $|R|$ y el relativo es $|R|/\max(B_+,B_-)$ cuando el denominador es positivo. Un balance seco sin cambios tiene error relativo cero. La tolerancia computacional es $10^{-9}\,\mathrm{m^3}+10^{-12}\max(B_+,B_-)$. El indicador de tolerancia acompaña el residuo sin modificarlo. Sirve para la aritmética de doble precisión y la suma de los intervalos de esta fase. Los umbrales de validación de campo requieren justificación independiente. [Implementación](../backend/water_balance.py) · [Marco de continuidad](ciencia/01-marco-teorico.md#12-balance-hídrico)

## Precipitación espacial

- El promedio aritmético es $P_m=\sum_i P_i/n$. Interpretarlo como lluvia areal requiere una muestra representativa.
- Thiessen usa $P_m=\sum_i P_iA_i/A_t$, donde $A_i$ es la intersección entre la celda de Voronoi de la estación y la cuenca de área $A_t$. [Thiessen, 1911](https://journals.ametsoc.org/view/journals/mwre/39/7/1520-0493_1911_39_1082b_pafla_2_0_co_2.xml) · [QGIS, Voronoi](https://docs.qgis.org/3.44/en/docs/user_manual/processing_algs/qgis/vectorgeometry.html#voronoi-polygons)
- IDW estima $P(x)=\left(\sum_i P_i d_i^{-k}\right)/\sum_i d_i^{-k}$. $d_i$ se mide en m y el exponente $k$ es adimensional. La evaluación numérica emplea los pesos equivalentes $(d_{\min}/d_i)^k$. En la ubicación de una estación se devuelve su valor. [Shepard, 1968](https://doi.org/10.1145/800186.810616)
- El método de isoyetas estima $P_m=\sum_j [(L_j+L_{j+1})/2]A_j/A_t$. $L_j$ son niveles de lluvia en mm. Los niveles extremos coinciden con el mínimo y el máximo observados. En lluvia uniforme hay una única franja con ambos límites iguales. Las franjas sin superficie conservan aporte cero.

## Pico racional

$Q_p=C i A(1000/3600)=C i A/3.6$ en m³/s. $C$ es adimensional, $i$ se expresa en mm/h y $A$ en km². Para superficies con distintos coeficientes, $C_p=\sum_i C_iA_i/\sum_i A_i$. La estimación auxiliar de lámina de evento es $CP$ y sus pérdidas agrupadas se evalúan separadamente como $(1-C)P$. Esta partición de láminas es una aproximación adicional. El método racional se aplica al caudal pico de una cuenca pequeña con intensidad uniforme representativa de Tc. [FHWA HEC-22, §4.2.2](https://www.fhwa.dot.gov/engineering/hydraulics/pubs/hif24006.pdf) · [RAS, artículo 135](https://normas.cra.gov.co/gestor/docs/resolucion_minviviendact_0330_2017.htm)

## SCS-CN de evento

Con $CN$ ajustado a la humedad, $S=25400/CN-254$ mm, $I_a=\lambda S$ y $W=\max(P-I_a,0)$. El valor inicial de λ es 0,20. La implementación emplea la forma equivalente $S=254(100-CN)/CN$ cerca del extremo $CN=100$. El exceso acumulado es $P_e=W^2/(W+S)$ y la retención posterior $F_a=SW/(W+S)$. Si $W+S=0$, ambos términos son cero. La abstracción efectivamente consumida es $\min(P,I_a)$. $V_e=1000P_eA$. La suma de $F_a$ y la abstracción se calcula a partir de sus ecuaciones. [USACE HEC-HMS](https://www.hec.usace.army.mil/confluence/hmsdocs/hmstrm/canopy-surface-infiltration-and-runoff-volume/infiltration/scs-curve-number-loss-model) · [NRCS NEH 630, subparte H, 2025](https://directives.nrcs.usda.gov/sites/default/files2/1754923466/Subpart%20H%20%E2%80%93%20Estimation%20of%20Direct%20Runoff%20from%20Storm%20Rainfall.pdf)

En un intervalo con exceso disponible inicial $W_0$ y final $W_1$, defina $s_j=S/(W_j+S)$ y $r_j=W_j/(W_j+S)$. Las formas estables de las diferencias son $\Delta F_a=\Delta W\,s_0s_1$ y $\Delta P_e=\Delta W(r_0+s_0r_1)$. Para $S=W_j=0$ se toma $s_j=0$ y $r_j=1$, coherente con el caso impermeable. Se informa la máxima discrepancia entre acumulación de incrementos y fórmula acumulada. Los términos se calculan en cada celda antes de sumar volúmenes. [Cálculo por evento](../backend/scs_cn.py) · [Casos analíticos](pruebas_cientificas.md)

El pico SCS de la API histórica usa $T_p=D/2+0.6T_c$ en horas y $Q_p=0.208\,A P_e/T_p$. Es un pico indicativo para un bloque efectivo uniforme. Suponer que la duración total representa ese bloque requiere justificación. [NRCS NEH 630, hidrogramas](https://directives.nrcs.usda.gov/sites/default/files2/1712930620/7303.pdf)

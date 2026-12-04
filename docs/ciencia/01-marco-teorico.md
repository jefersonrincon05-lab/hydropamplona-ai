# 1. Marco teórico

## 1.1 Ciclo hidrológico y sistema de estudio

El ciclo hidrológico describe la circulación del agua entre la atmósfera, la superficie, el subsuelo y los cuerpos de agua. Para un evento de lluvia sobre una cuenca de montaña con un núcleo urbano, el sistema se modela como un volumen de control con entradas, almacenamientos y salidas (Chow, Maidment y Mays, 1988, cap. 1–2):

- **Entrada:** precipitación P(x, y, t).
- **Almacenamientos:** intercepción por la vegetación, almacenamiento en depresiones, humedad del suelo, agua subterránea y lámina en superficie y en cauces.
- **Pérdidas o abstracciones:** intercepción, infiltración, almacenamiento en depresiones y evapotranspiración. Esta última es despreciable durante una tormenta y dominante a escala mensual o anual.
- **Salidas:** escorrentía directa en la salida, flujo base y percolación profunda.

La escala temporal define qué procesos importan. En un evento de horas dominan la intensidad de la lluvia, la infiltración, el almacenamiento superficial y el tránsito. En balances mensuales o anuales dominan la evapotranspiración y el agua subterránea. HydroPamplona AI trabaja a escala de **evento**. Cualquier balance de largo plazo requiere otro modelo, por ejemplo SWAT.

## 1.2 Balance hídrico

Conservación de masa para un volumen de control con superficie A:

$$\frac{dS}{dt} = P(t)\,A - E(t)\,A - F(t)\,A - Q_{out}(t) + Q_{in}(t)$$

En forma de lámina acumulada para un evento sin aportes externos, con E ≈ 0:

$$P = I_a + F_a + P_e + \Delta S_{sup}$$

donde Ia agrupa intercepción, almacenamiento en depresiones e infiltración inicial, Fa es la infiltración posterior, Pe la escorrentía directa y ΔS el agua aún almacenada en superficie al final de la simulación. Todo modelo de la plataforma debe **reportar el residuo** de esta ecuación ([09 §9.3](09-limitaciones-e-incertidumbre.md)).

## 1.3 Precipitación

- **Medición:** pluviómetros (acumulado diario), pluviógrafos y estaciones automáticas (intensidad), radar y satélite. Solo los registros de alta resolución temporal permiten construir curvas IDF e hietogramas.
- **Variabilidad espacial:** en los Andes el efecto orográfico produce gradientes de lluvia con la altura y la exposición a los vientos. Esos gradientes no se capturan con pocas estaciones de fondo de valle (hallazgo A-06).
- **Promedio areal:** aritmético, Thiessen, isoyetas, IDW y kriging ([02 §1–5](02-ecuaciones-y-unidades.md)).
- **Curvas IDF:** relacionan la intensidad media máxima con la duración y el período de retorno T. Se construyen con los máximos anuales por duración, ajustados a una distribución de extremos (Gumbel, GEV, log-Pearson III).
- **Período de retorno:** $T = 1/p$, donde p es la probabilidad anual de excedencia. La probabilidad de al menos una excedencia en n años es $R = 1 - (1 - 1/T)^n$. Por ejemplo, T = 100 años en n = 50 años da R = 39,5 %.
- **Hietograma de diseño:** distribución temporal de la lluvia. Métodos habituales: bloques alternos derivados de la IDF (Chow et al., 1988, §14.4) y curvas de Huff (1967). Las distribuciones SCS tipo I, IA, II y III se derivaron para Estados Unidos y no se transfieren a Colombia sin justificación.

## 1.4 Intercepción y almacenamiento superficial

La intercepción retiene unos pocos milímetros por evento, según el índice de área foliar y el tipo de cobertura. El almacenamiento en depresiones va de 1–2 mm en superficies impermeables a varios milímetros en suelos con microrrelieve; SWMM los parametriza como `Dstore-Imperv` y `Dstore-Perv`. En SCS-CN ambos procesos están dentro de Ia = λS.

## 1.5 Infiltración

La infiltración depende de la conductividad hidráulica, la succión matricial, la humedad inicial y la intensidad de la lluvia. Si i > f, se produce escorrentía por exceso de infiltración (hortoniana). Si el suelo se satura desde abajo, se produce escorrentía por exceso de saturación, frecuente en laderas húmedas andinas y en suelos someros. Modelos:

- **Horton (1940):** empírico, con decaimiento exponencial de la capacidad de infiltración.
- **Green-Ampt (1911), con la extensión de Mein y Larson (1973) para lluvia:** físico, con un frente húmedo en forma de pistón y parámetros medibles (K, ψ, Δθ). Rawls, Brakensiek y Miller (1983) tabulan valores por textura.
- **SCS-CN:** empírico, agregado y calibrado para la lámina total de un evento. No describe la tasa instantánea de infiltración.

## 1.6 Evapotranspiración

Es irrelevante para un evento de pocas horas e indispensable en balances continuos y en la humedad antecedente. Método de referencia: FAO-56 Penman-Monteith (Allen et al., 1998). En la plataforma solo interviene a través de la condición de humedad antecedente.

## 1.7 Escorrentía superficial

La escorrentía directa empieza como flujo laminar en ladera (*sheet flow*), se concentra en surcos y cárcavas, y entra a los cauces. En la ciudad, los techos, calles y bordillos la conducen hacia sumideros y colectores. Una parte vuelve a la superficie cuando la red se sobrecarga. Para cuantificarla se distinguen:

1. **Generación:** cuánta lluvia se convierte en escorrentía (racional, SCS-CN, Green-Ampt).
2. **Tránsito:** cómo y cuándo llega a cada punto (hidrograma unitario, onda cinemática, onda difusiva, Saint-Venant, aguas someras 2D).

Los métodos de generación no producen profundidades ni velocidades. Los indicadores de un modelo de generación nunca se rotulan como inundación.

## 1.8 Caracterización morfométrica de cuencas

| Parámetro | Definición | Uso |
| --- | --- | --- |
| Área A, perímetro P | Del polígono de la cuenca | Escala, método aplicable |
| Coeficiente de compacidad (Gravelius) | $K_c = 0{,}282\,P/\sqrt{A}$ | Kc ≈ 1 indica forma circular y respuesta rápida |
| Factor de forma (Horton) | $R_f = A/L_b^2$ | Elongación |
| Longitud del cauce principal L y pendiente S | Desde la divisoria hasta la salida | Tiempo de concentración |
| Densidad de drenaje | $D_d = \sum L_i / A$ | Eficiencia de la red |
| Orden de Strahler (1957) | Jerarquía de la red | Escala de la red |
| Curva hipsométrica | Fracción de área por encima de cada altura relativa | Estado de madurez del relieve (Strahler, 1952) |
| Integral hipsométrica | $HI \approx (\bar z - z_{min})/(z_{max} - z_{min})$ | Indicador resumido |
| Número de Melton | $M = (z_{max} - z_{min})/\sqrt{A}$, con relieve en km y A en km² | Discriminar cuencas propensas a flujos torrenciales o de detritos (Wilford et al., 2004) |

Para el municipio de Pamplona, con el DEM incluido, la integral hipsométrica es de 0,483 ([05 §5.1](05-fuentes-geograficas-pamplona.md)).

## 1.9 Tiempo de concentración

Es el tiempo que tarda el agua en viajar desde el punto hidráulicamente más lejano hasta la salida. Gobierna la duración crítica del método racional y el tiempo al pico del hidrograma unitario. Existen fórmulas empíricas (Kirpich, Témez, California, Giandotti, retardo SCS) y el método de velocidades de TR-55, que suma tramos de flujo laminar, flujo concentrado poco profundo y cauce con Manning. Las fórmulas empíricas difieren en factores de 2 a 5 sobre la misma cuenca. Se reportan varias, con su rango de origen, y nunca un único valor sin contexto ([03 §10](03-condiciones-de-aplicacion.md)).

## 1.10 Hidrogramas

- **Hidrograma unitario (Sherman, 1932):** respuesta a una lámina unitaria de exceso de duración D. Hipótesis: linealidad e invariancia temporal.
- **Hidrograma unitario adimensional SCS:** forma fija, con $T_p = D/2 + t_{lag}$, $t_{lag} \approx 0{,}6\,T_c$ y un pico de 0,208 A/Tp en m³/s por mm.
- **Convolución:** el hidrograma de escorrentía directa es la suma de hidrogramas unitarios desplazados y escalados por los incrementos de exceso.

## 1.11 Hidrología y drenaje urbano

La urbanización aumenta la fracción impermeable conectada, reduce Ia y Tc, aumenta el volumen y el pico, y adelanta la respuesta. El drenaje urbano funciona en dos niveles:

1. **Sistema menor:** sumideros, colectores y alcantarillado pluvial, diseñado para T de pocos años.
2. **Sistema mayor:** calles, cunetas y cauces, que transportan el exceso cuando el sistema menor se satura.

La modelación dual 1D (red) – 2D (superficie) representa ambos y su intercambio (SWMM acoplado a un modelo 2D, o HEC-RAS 2D con conexiones). En Colombia, el diseño de alcantarillado pluvial se rige por la **Resolución 0330 de 2017** del Ministerio de Vivienda (RAS), modificada por la **Resolución 0799 de 2021** ([03 §3.12](03-condiciones-de-aplicacion.md)).

## 1.12 Hidráulica de canales abiertos

Un flujo puede ser permanente o no permanente, uniforme o variado, y subcrítico o supercrítico según el número de Froude $Fr = V/\sqrt{g\,h}$. En laderas y quebradas de montaña con pendientes altas el flujo tiende a ser supercrítico, con resaltos al cambiar la pendiente. Esto limita las aproximaciones que desprecian la inercia ([03 §3.16–3.19](03-condiciones-de-aplicacion.md)). Las ecuaciones de base son la continuidad, la cantidad de movimiento y una ley de fricción (Manning) (Chow, 1959).

## 1.13 Modelación hidráulica bidimensional

Las ecuaciones de aguas someras 2D, promediadas en la vertical, calculan la profundidad h y el caudal unitario (qx, qy) en una malla. Son la base de HEC-RAS 2D, LISFLOOD-FP, Iber, ANUGA y Landlab OverlandFlow. Con un DEM y una precipitación neta, permiten calcular profundidades, velocidades, tiempos de llegada y extensión de la inundación. Su fiabilidad está limitada por la resolución y la calidad del terreno, la rugosidad y los datos de calibración, no por las ecuaciones. Las aproximaciones de onda cinemática y difusiva simplifican el término de inercia ([02 §16–19](02-ecuaciones-y-unidades.md)).

## 1.14 Acumulación topográfica frente a inundación hidráulica

| | Acumulación de flujo (D8, D∞, MFD) | Inundación calculada hidráulicamente |
| --- | --- | --- |
| Magnitud | Número de celdas o área aguas arriba (km²) | Profundidad (m), velocidad (m/s), caudal (m³/s) |
| Tiempo | No tiene | Evoluciona en el tiempo |
| Lluvia | No interviene | Entrada del modelo |
| Física | Geometría del terreno | Conservación de masa y cantidad de movimiento |
| Uso válido | Red de drenaje, divisorias, cuencas | Amenaza por inundación, con calibración |

Una celda con acumulación alta no está necesariamente inundada, y una zona plana con acumulación baja puede encharcarse. La interfaz debe rotular cada capa con su magnitud y su unidad.

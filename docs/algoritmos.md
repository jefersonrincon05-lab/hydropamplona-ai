# Algoritmos del motor en fase 1

Las ecuaciones, variables, unidades y fuentes se describen en [ecuaciones](ecuaciones.md). La [base científica de Claude](ciencia/04-algoritmos-y-pseudocodigo.md) conserva el pseudocódigo de los componentes posteriores.

| Cálculo | Implementación | Verificación |
| --- | --- | --- |
| Unidades y ponderación por área | [hydro_units.py](../backend/hydro_units.py) | Lámina unitaria, inversión dimensional y C ponderado |
| Balance | [water_balance.py](../backend/water_balance.py) | Dos celdas cerradas, almacenamiento decreciente y residuo conocido |
| Racional y precipitación | [science.py](../backend/science.py) | Pico exacto, cuatro Voronoi de áreas conocidas y franjas lineales |
| SCS-CN de evento | [scs_cn.py](../backend/scs_cn.py) | Umbral, CN=100, partición temporal y CN distintos por área |
| Comparación espacial | [scenario.py](../backend/scenario.py) | Volumen por zona, membresía Thiessen y suma areal |

## Precipitación

~~~text
validar geometría, identificadores, posiciones y láminas del evento
proyectar a LAEA local y calcular área de cuenca
aritmético = suma de láminas / número de estaciones
para cada estación:
    intersectar semiplanos de puntos más cercanos a esa estación
    recortar la celda Voronoi con la cuenca
    calcular áreas y aportes ponderados
evaluar IDW en bloques de 2048 nodos
interpolar linealmente en dos triángulos por celda
recortar cada triángulo por niveles de lluvia y las franjas por la cuenca
medir unión, suma, diferencia simétrica y superposición de ambas particiones
exportar los polígonos y líneas en WGS 84
~~~

Para una partición, se compara el área de la diferencia simétrica de la unión con la cuenca. La suma de áreas menos el área de la unión identifica solapes. La tolerancia en m² es el máximo entre $10^{-7}A_t$ y cuatro pasos de la precisión geométrica de 1 µm por el perímetro, acotado a $10^{-4}A_t$. Se rechaza una unión vacía o fuera de tolerancia. Los pesos dividen por el área de la cuenca medida en la misma proyección. El intervalo de isoyetas parte del mínimo, termina en el máximo y puede tener una última franja más estrecha.

## Racional, SCS-CN y balance

~~~text
validar rangos y convertir mm × km² a m³
racional:
    ponderar C cuando hay subáreas y calcular pico y lámina auxiliar
    informar condición de área y duración frente a Tc
SCS-CN:
    ajustar CN por humedad y obtener S e Ia una vez por celda
    acumular los intervalos de lluvia del evento
    obtener la lámina acumulada y diferencias estables de exceso y pérdidas
    convertir a volumen antes de sumar contribuciones espaciales
balance:
    comparar las dos partes con cambio de almacenamiento explícito
    conservar residuo firmado, absoluto y relativo
    evaluar tolerancia tanto por intervalo y celda como para el total
~~~

El cálculo temporal asume CN, λ y humedad constantes durante el evento, y conserva la abstracción inicial entre intervalos. El cálculo por celda genera aporte en su origen y carece de tránsito. Los términos agrupados de C·P y SCS-CN van a `other_losses_m3`. Usar un término de infiltración adicional sobre la misma lluvia duplicaría pérdidas. [Pruebas y límites](pruebas_cientificas.md)

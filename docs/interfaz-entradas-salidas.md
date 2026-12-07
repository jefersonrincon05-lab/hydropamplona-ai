# Interfaz: ingreso de datos y salidas

## Reglas de ingreso (`frontend/src/fields.tsx`)

Todos los campos numéricos usan el componente `NumericField`:

- **Sin negativos.** El signo «-» se descarta y se avisa. Solo las coordenadas geográficas admiten negativos, porque la longitud de Pamplona es oeste (≈ −72,65°).
- **Cero.** Se admite cuando tiene sentido físico: lluvia, intensidad, C, porcentajes, λ.
- **Mayor que cero.** La duración, el área, el tiempo de concentración, el intervalo de isoyetas y la potencia IDW deben ser positivos; con 0 el cálculo no tiene sentido y el campo lo explica.
- **Formato.** Admite coma o punto decimal y botones − / +. Las flechas ↑ / ↓ cambian el valor en un paso (con Mayús, en 10 pasos).
- **Rango.** Los valores fuera de rango se marcan en rojo y, al salir del campo, se ajustan al límite más cercano.
- **Validación en el servidor.** Rechaza con 422 las mismas entradas (`tests/test_validacion_entradas.py`).

| Campo | Rango |
|---|---|
| Intensidad | 0 – 500 mm/h |
| Duración | > 0 – 1440 min |
| Precipitación acumulada | 0 – 3000 mm |
| Área | > 0 – 15 000 km² |
| Tiempo de concentración | > 0 – 1440 min |
| Impermeable + vegetación | ≤ 100 % (cada tope depende del otro) |
| C | 0 – 1 |
| CN | 30 – 100 |
| λ | 0 – 1 |
| Celda IDW | 10 – 5000 m |
| Intervalo de isoyetas | > 0 mm |
| Potencia IDW | > 0 – 10 |
| Altura de edificio (Ciudad 3D) | 1 – 80 m |
| Lluvia de la simulación | > 0 – 500 mm |
| Duración de la simulación | 5 – 1440 min |

### Avisos de coherencia (no bloquean el cálculo)

- **P ≠ i · D:** P queda «desvinculada»; se muestra la intensidad media equivalente y un botón para volver a vincularla.
- **D < Tc con el método racional:** no toda la cuenca aporta a la vez y el pico se sobrestima.
- **Área ≥ 0,8 km² con el método racional:** queda fuera del rango de referencia de HEC-22.
- **Intensidad > 150 mm/h:** verificar con una curva IDF de estación IDEAM.
- **λ > 0,3:** valor poco habitual (TR-55 usa 0,20).
- **Salida de cuenca fuera del DEM municipal:** solo sirve con un DEM propio que cubra el punto.

## Salidas (`frontend/src/HydroResults.tsx`)

- **Indicadores:**
  - lámina escurrida, con el porcentaje de la lluvia que escurre;
  - caudal pico en m³/s y L/s, y caudal específico en L/s·ha;
  - volumen, con su equivalencia en piscinas olímpicas de 2500 m³.
- **Reparto de la lluvia:** escorrentía directa frente a pérdidas, para el método racional y el SCS-CN.
- **Hidrograma en la salida:**
  - Se dibuja un triángulo NRCS con el Qp y el tp que calcula el motor (`backend/science.py`).
  - La base del triángulo es tb = 2,67·tp, la forma que implica el factor de pico 484 (0,208 en SI). Así, el área del triángulo reproduce el volumen calculado.
  - El método racional entrega un solo valor de pico en t = Tc; se dibuja como línea de referencia, no como hidrograma.
  - No se añadieron ecuaciones nuevas.
- **Comparación de métodos:** lámina, coeficiente equivalente Q/P, caudal pico y volumen.

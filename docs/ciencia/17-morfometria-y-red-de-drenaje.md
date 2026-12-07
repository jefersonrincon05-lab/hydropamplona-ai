# 17 · Delimitación de la cuenca del río Pamplonita, red de cauces y morfometría

Módulo: `backend/morphometry.py`, llamado desde `terrain.delineate_catchment`.
Endpoints:
- `GET /api/cuenca/pamplonita`
- `POST /api/terrain/catchment?umbral_km2=…`

Pruebas: `tests/test_morfometria.py`.

## Cuenca por defecto

| Dato | Valor |
|---|---|
| DEM | Copernicus GLO-30, DSM de 30 m reproyectado a EPSG:9377. Acondicionado con quema de los cauces IGAC 1:25 000 (5 m) y relleno priority-flood + ε |
| Salida | 7,38941° N, 72,62627° O, sobre el cauce D8 del río Pamplonita aguas abajo de la cabecera |
| Criterio de la salida | Es el primer punto aguas abajo cuya cuenca contiene el 100 % del perímetro urbano. Es una elección de análisis, no una estación hidrométrica |
| Resultado | A ≈ 44,1 km². La cuenca no toca el borde del DEM |

## Red de cauces

- Una celda es cauce si drena al menos el umbral Au. Por defecto Au = 0,1 km²; en cuencas pequeñas se usa A/50, con un mínimo de 25 celdas.
- Orden de Strahler: una cabecera tiene orden 1. Cuando confluyen dos cauces del mismo orden u, el resultado es de orden u+1; en cualquier otro caso se conserva el orden mayor.
- Un segmento de orden u empieza donde ninguna entrada tiene el orden u. Sus longitudes siguen los pasos D8 (√2·celda en diagonal).
- **La red derivada depende de Au.** La densidad de drenaje, Nu y Rb cambian con el umbral, que puede cambiarse en la interfaz. Como referencia se informa también la densidad calculada con los cauces IGAC recortados a la cuenca.

## Parámetros

| Grupo | Parámetro | Ecuación |
|---|---|---|
| Forma | Perímetro P | Polígono simplificado con Douglas-Peucker (tolerancia de una celda). El perímetro escalonado se reporta aparte |
| | Longitud axial Lb | Distancia recta desde la salida hasta la celda más lejana |
| | Gravelius Kc | 0,282·P/√A |
| | Factor de forma Kf | A/Lb² |
| | Circularidad Rc | 4πA/P² |
| | Elongación Re | 2√(A/π)/Lb |
| | Rectángulo equivalente | L, l = Kc√A/1,128 · [1 ± √(1 − (1,128/Kc)²)] |
| Relieve | Relieve H | Hmáx − Hmín |
| | Relación de relieve Rh | H/Lb |
| | Número de rugosidad | Dd·H (km) |
| | Integral hipsométrica | (Hmed − Hmín)/H (Pike y Wilson, 1971) |
| Drenaje | Densidad Dd | ΣL/A |
| | Frecuencia Fs | ΣN/A |
| | Constante de mantenimiento C | 1/Dd |
| | Longitud de flujo superficial Lo | 1/(2Dd) |
| | Relación de bifurcación | Rb = Nu/Nu+1, media y ponderada (Schumm) |
| | Relación de longitudes | RL = L̄u+1/L̄u |
| Cauce principal | Longitud Lc | Trayectoria D8 más larga |
| | Pendiente media | ΔH/Lc |
| | Pendiente 10-85 | Desnivel entre el 10 % y el 85 % de Lc |
| | Taylor-Schwarz | [n/Σ(1/√Si)]², n = 10 tramos |
| | Sinuosidad | Lc/distancia recta |

Los valores de Kc, Kf, Re y HI se interpretan con las clases habituales: Gravelius; Horton; Schumm; Strahler (1952).

Tc se calcula con Lc y ΔH del cauce principal usando `hydrograph.concentration_times`.
Para una cuenca de ~44 km² de montaña, Kirpich y California (desarrolladas en cuencas
pequeñas) dan valores mucho menores que Témez. Por eso la interfaz destaca Témez y
muestra la dispersión entre métodos.

## Limitaciones

- El DEM es un DSM de 30 m: incluye vegetación y edificios. El perfil del cauce usa la envolvente no creciente para quitar las contrapendientes.
- La red derivada del DEM no reemplaza la cartografía oficial. Su densidad (≈ 2,0 km/km² con 0,1 km²) es menor que la de la cartografía IGAC (≈ 2,9 km/km²).
- La cuenca es topográfica: no considera trasvases, alcantarillado ni aguas subterráneas.

## Referencias

- Horton (1945)
- Strahler (1952, 1957)
- Schumm (1956)
- Miller (1953)
- Melton (1957)
- Pike y Wilson (1971)
- Taylor y Schwarz (1952)
- Gravelius (1914)
- López Cadenas de Llano y Mintegui (1987)

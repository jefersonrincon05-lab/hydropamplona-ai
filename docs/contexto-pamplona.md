# Contexto hidrológico y geológico de Pamplona

Esta es la introducción del proyecto. La plataforma la muestra en la página «Contexto de Pamplona», que se abre por defecto.

Los datos marcados **[verificar]** vienen de fuentes secundarias. Las cifras marcadas «plataforma» salen de los datos que procesa HydroPamplona.

## Datos clave

| Dato | Valor | Fuente |
|---|---|---|
| Altitud de la cabecera | ≈ 2300 m (las fuentes dan 2200 – 2340 m; la estación ISER del IDEAM está a 2340 m) | Minambiente, Santurbán cap. 3; Britannica |
| Relieve del DTM urbano | 2182 – 2748 m | plataforma (DTM IGAC de 4 m) |
| Cuenca del Pamplonita a la salida urbana | 36,1 km² (D8) y 36,4 km² (Global Watershed / MERIT-Hydro) | plataforma |
| Lluvia regional | ≈ 1180 mm/año, régimen bimodal (abril-mayo y octubre-noviembre) | NASA POWER (reanálisis, solo contexto); Minambiente |
| Lluvia anual en la cuenca del Pamplonita | ≈ 900 mm (valle) a ≈ 2700 mm (norte) | Minambiente, plataforma colaborativa del río Pamplonita |
| Nacimiento del Pamplonita | 3000 – 3300 m, páramo de Fontibón, cerro de Altogrande | Cúcuta Nuestra; Wikipedia [verificar] |
| Longitud del Pamplonita | ≈ 155 km, hasta el río Zulia (cuenca del Catatumbo, lago de Maracaibo) | Wikipedia [verificar]; Minambiente |
| Amenaza sísmica | Alta (Aa 0,30; Av 0,25) | Boletín de Ciencias de la Tierra, UNAL [verificar en NSR-10 A-4 / SGC] |
| Impermeabilidad del casco urbano | 49 %, CN medio 84,6 | plataforma (malla de simulación de 8 m, coberturas IGAC/WorldCover, suelo grupo C supuesto) |

## Hidrología

- **El río.** El Pamplonita nace muy cerca de la ciudad. Baja por un valle estrecho y profundo, con deslizamientos frecuentes sobre el cauce que aportan sedimento hasta Cúcuta (Cúcuta Nuestra; Corponor, POMCA del río Pamplonita).
- **Abastecimiento.** La vertiente del Pamplonita alimenta los acueductos de Pamplona, Pamplonita, Herrán, Chinácota, Bochalema, Los Patios, Villa del Rosario y Cúcuta (Gobernación de Norte de Santander, 2023). Pamplona es el primer centro urbano que vierte aguas residuales al río.
- **Crecientes.** En abril de 2026 se declaró alerta máxima en la cuenca, con afectaciones reportadas en Pamplona (724 Noticias). La prensa regional ha descrito arroyos en el casco urbano que inundaron barrios (La Opinión).

## Geología

- **Basamento.** La ciudad está sobre el Macizo de Santander, de rocas ígneas y metamórficas. Incluye el Neis de Bucaramanga (Precámbrico), la Formación Silgará (esquistos verdes y filitas), ortoneises y la Formación Floresta, del Devónico (Ward, Goldsmith et al., SGC; Ingeominas).
- **Tectónica.** La zona pertenece a la Cuña o Indentor de Pamplona, con la Falla de Chitagá-Pamplona y el sistema Pamplona-Las Mercedes (Velandia, UNAL; ResearchGate). El levantamiento del macizo continúa hasta hoy (SGC).
- **Sismos.** El terremoto de Cúcuta de 1875 causó daños considerables en Pamplona (SGC; El Tiempo).
- **Implicación hidrológica.** Esto es una inferencia general, no un estudio geotécnico. Las rocas fracturadas, los suelos residuales y las laderas empinadas favorecen una escorrentía rápida. Con lluvias intensas y prolongadas aparecen movimientos en masa (La Opinión).

## Por qué es un caso particular

1. **Ciudad en la cabecera.** La cuenca es pequeña, los tiempos de concentración son cortos y la respuesta llega en minutos. De ahí la hidrología de evento: método racional y SCS-CN con Tc y duración.
2. **Relieve extremo.** Unos 1300 – 4270 m en el DEM regional. Por eso hacen falta el DTM de 4 m, las direcciones D8 y la delimitación de cuencas.
3. **Ciudad compacta e impermeable.** Las calles funcionan como canales hacia las quebradas El Escorial y Monteadentro. La plataforma lo simula celda a celda.
4. **Pocos datos de lluvia.** Hay pocas estaciones con serie larga y el reanálisis no sirve para IDF. La plataforma explicita los supuestos y usa Thiessen, isoyetas e IDW con estaciones.
5. **Expansión urbana.** Para evaluarla están los escenarios de impermeabilización y de recuperación vegetal.
6. **Efecto aguas abajo.** Las decisiones en la cabecera repercuten en acueductos regionales. Los resultados se exportan para planificación y POMCA.

**Alcance.** La plataforma no es un modelo hidráulico 2D ni un estudio de amenaza por remoción en masa o sismo. Esos estudios los exige el Decreto 1807 de 2014 (compilado en el Decreto 1077 de 2015). El diseño requiere curvas IDF del IDEAM y el período de retorno de la Resolución 0330 de 2017.

## Fuentes

- [SGC — Geología de los cuadrángulos H-12 Bucaramanga y H-13 Pamplona](https://revistas.sgc.gov.co/index.php/boletingeo/article/view/383)
- [Velandia — Cinemática de las fallas mayores del Macizo de Santander (UNAL)](https://repositorio.unal.edu.co/bitstream/handle/unal/63257/TesisDoct_FranciscoVelandia.pdf?sequence=1&isAllowed=y)
- [Present-day structural frame of the Santander Massif and Pamplona Wedge](https://www.researchgate.net/publication/341464690_Present-day_structural_frame_of_the_Santander_Massif_and_Pamplona_Wedge_The_interaction_of_the_Northern_Andes)
- [Ingeominas — Informe hidrogeológico del Macizo de Santander](https://santurban.minambiente.gov.co/images/Pdf_santurban/Propuestas/Otras_regiones/INFORME_HIDROGEOLOGICO_DEL_MACIZO_DE_SANTANDER.pdf)
- [Minambiente — Plataforma colaborativa río Pamplonita](https://www.minambiente.gov.co/gestion-integral-del-recurso-hidrico__trashed/plataformas-colaborativas/plataforma-colaborativa-4-rio-pamplonita/)
- [Minambiente — Estado actual del páramo de Santurbán, cap. 3](https://santurban.minambiente.gov.co/images/Pdf_santurban/antecedentes/Estado-Actual-Paramo-Santurban_Capitulo3.pdf)
- [Corponor — POMCA del río Pamplonita, tomo IV](https://corponor.gov.co/publica_recursos/pomca/TOMO_IV_SINTESIS_Y_ANALISIS_SITUACIONAL.pdf)
- [Gobernación de Norte de Santander — Balance de gestión 2020-2023, Agua Potable](https://administrador.nortedesantander.gov.co/wp-content/uploads/2023/11/BALANCE-DE-GESTION-2020-2023-SECRETARIA-DE-AGUA-POTABLE-Y-SANEAMIENTO-BASICO.pdf)
- [Cúcuta Nuestra — Río Pamplonita](https://cucutanuestra.com/temas/geografia/rio_pamplonita_.htm)
- [Wikipedia — Pamplonita River](https://en.wikipedia.org/wiki/Pamplonita_River)
- [UNAL — Boletín de Ciencias de la Tierra](https://revistas.unal.edu.co/index.php/rbct/article/download/85411/87703?inline=1)
- [SGC — Consulta de amenaza sísmica](https://amenazasismica.sgc.gov.co/portal/sites/)
- [SGC — El sismo de Cúcuta cumple 150 años](https://www2.sgc.gov.co/Noticias/Paginas/El-devastador-sismo-de-Cucuta-cumple-150-anos.aspx)
- [El Tiempo — Terremotos más fuertes de Colombia](https://www.eltiempo.com/vida/ciencia/estos-son-los-seis-terremotos-mas-fuertes-que-se-han-registrado-en-colombia-738263)
- [La Opinión — Emergencias por lluvias](https://laopinion.co/region/emergencias-por-lluvias-en-norte-de-santander-dejan-vias-cerradas-alertas-y-riesgo-en-varios)
- [724 Noticias — Alerta máxima río Pamplonita (abril de 2026)](https://724noticias.com.co/2026/04/26/alerta-maxima-en-norte-de-santander-rio-pamplonita-en-niveles-criticos-por-lluvias/)
- [La Opinión — ¿Por qué se está «abriendo» la tierra?](https://laopinion.co/premium/region/por-que-se-esta-abriendo-la-tierra-en-norte-de-santander)
- [Britannica — Pamplona, Colombia](https://britannica.com/place/Pamplona-Colombia)

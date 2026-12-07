# Contexto hidrológico y geológico de Pamplona

Esta es la introducción del proyecto. La plataforma la muestra en la página «Contexto de Pamplona», que se abre por defecto.

Solo se incluyen datos comprobables en fuentes oficiales (SGC, Minambiente, Corponor, Gobernación, IDEAM) o académicas, y cifras calculadas por la plataforma (marcadas «plataforma»). Se retiraron los datos en que las fuentes discrepan o que solo aparecen en fuentes secundarias: longitud del río (155 o 157 km según la fuente), altitud del nacimiento (3000 – 3300 m), coeficientes Aa/Av y reportes de prensa sin fecha. Los coeficientes sísmicos deben consultarse en la NSR-10 o en el visor oficial del SGC.

## Datos clave

| Dato | Valor | Fuente |
|---|---|---|
| Estación climatológica ISER (IDEAM) | 2340 m | Minambiente, Santurbán cap. 3 |
| Relieve del DTM urbano | 2182 – 2748 m | plataforma (DTM IGAC de 4 m) |
| Cuenca del Pamplonita a la salida urbana | 36,1 km² (D8) y 36,4 km² (Global Watershed / MERIT-Hydro) | plataforma |
| Lluvia regional | ≈ 1180 mm/año, régimen bimodal (abril-mayo y octubre-noviembre) | NASA POWER (reanálisis, solo contexto); Minambiente |
| Lluvia anual en la cuenca del Pamplonita | ≈ 900 mm (valle) a ≈ 2700 mm (norte) | Minambiente, plataforma colaborativa del río Pamplonita |
| Cuenca del Pamplonita | Gran cuenca del Catatumbo, cuenca mayor del río Zulia; nace en el municipio de Pamplona | Minambiente; Corponor (POMCA) |
| Impermeabilidad del casco urbano | 49 %, CN medio 84,6 | plataforma (malla de simulación de 8 m, coberturas IGAC/WorldCover, suelo grupo C supuesto) |

## Hidrología

- **El río.** El Pamplonita nace en el municipio de Pamplona y desemboca en el río Zulia, en la gran cuenca del Catatumbo. Su cuenca está ordenada por el POMCA de Corponor (Minambiente; Corponor).
- **Abastecimiento.** La vertiente del Pamplonita alimenta los acueductos de Pamplona, Pamplonita, Herrán, Chinácota, Bochalema, Los Patios, Villa del Rosario y Cúcuta (Gobernación de Norte de Santander, 2023).

## Geología

- **Basamento.** La ciudad está sobre el Macizo de Santander, de rocas ígneas y metamórficas. Incluye el Neis de Bucaramanga (Precámbrico), la Formación Silgará (esquistos verdes y filitas), ortoneises y la Formación Floresta, del Devónico (Ward, Goldsmith et al., SGC; Ingeominas).
- **Tectónica.** La zona pertenece a la Cuña o Indentor de Pamplona, con la Falla de Chitagá-Pamplona y el sistema Pamplona-Las Mercedes (Velandia, UNAL; ResearchGate). El levantamiento del macizo continúa hasta hoy (SGC).
- **Sismos.** El terremoto de Cúcuta de 1875 causó daños considerables en Pamplona (SGC). Los coeficientes Aa y Av se consultan en la NSR-10 o en el visor del SGC.
- **Implicación hidrológica.** Inferencia general de hidrogeología, no un estudio geotécnico: las rocas ígneas y metamórficas tienen baja permeabilidad primaria y el agua circula por fracturas; con laderas empinadas, la lluvia intensa se convierte pronto en escorrentía.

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
- [SGC — Consulta de amenaza sísmica](https://amenazasismica.sgc.gov.co/portal/sites/)
- [SGC — El sismo de Cúcuta cumple 150 años](https://www2.sgc.gov.co/Noticias/Paginas/El-devastador-sismo-de-Cucuta-cumple-150-anos.aspx)
- [Britannica — Pamplona, Colombia](https://britannica.com/place/Pamplona-Colombia)
- [NASA POWER (MERRA-2), procesado en la plataforma](https://power.larc.nasa.gov/)

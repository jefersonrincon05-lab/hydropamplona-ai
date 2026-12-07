/** Introducción: contexto hidrológico y geológico de Pamplona y por qué se modela.
 *
 * Cada dato lleva su fuente. Las cifras marcadas «plataforma» salen de los datos que procesa
 * HydroPamplona (DEM, coberturas, NASA POWER); las marcadas [verificar] provienen de fuentes
 * secundarias y deben contrastarse con el documento oficial antes de usarse en diseño.
 */
import { ArrowRight, BookOpen, CloudRain, Droplets, Layers, Mountain, ShieldAlert, Waves } from 'lucide-react'
import ClimateContext from './ClimateContext'

type Source = { id: number; label: string; url: string }

const sources: Source[] = [
  { id: 1, label: 'Ward, Goldsmith et al. — Geología de los cuadrángulos H-12 Bucaramanga y H-13 Pamplona (Boletín Geológico, SGC)', url: 'https://revistas.sgc.gov.co/index.php/boletingeo/article/view/383' },
  { id: 2, label: 'Velandia — Cinemática de las fallas mayores del Macizo de Santander (tesis doctoral, UNAL)', url: 'https://repositorio.unal.edu.co/bitstream/handle/unal/63257/TesisDoct_FranciscoVelandia.pdf?sequence=1&isAllowed=y' },
  { id: 3, label: 'Present-day structural frame of the Santander Massif and Pamplona Wedge (ResearchGate)', url: 'https://www.researchgate.net/publication/341464690_Present-day_structural_frame_of_the_Santander_Massif_and_Pamplona_Wedge_The_interaction_of_the_Northern_Andes' },
  { id: 4, label: 'Ingeominas — Informe hidrogeológico del Macizo de Santander', url: 'https://santurban.minambiente.gov.co/images/Pdf_santurban/Propuestas/Otras_regiones/INFORME_HIDROGEOLOGICO_DEL_MACIZO_DE_SANTANDER.pdf' },
  { id: 5, label: 'Minambiente — Plataforma colaborativa 4: río Pamplonita', url: 'https://www.minambiente.gov.co/gestion-integral-del-recurso-hidrico__trashed/plataformas-colaborativas/plataforma-colaborativa-4-rio-pamplonita/' },
  { id: 6, label: 'Minambiente — Estado actual del páramo de Santurbán, capítulo 3 (estación ISER Pamplona, 2340 m)', url: 'https://santurban.minambiente.gov.co/images/Pdf_santurban/antecedentes/Estado-Actual-Paramo-Santurban_Capitulo3.pdf' },
  { id: 7, label: 'Corponor — POMCA del río Pamplonita, tomo IV: análisis y síntesis', url: 'https://corponor.gov.co/publica_recursos/pomca/TOMO_IV_SINTESIS_Y_ANALISIS_SITUACIONAL.pdf' },
  { id: 8, label: 'Gobernación de Norte de Santander — Balance de gestión 2020-2023, Secretaría de Agua Potable', url: 'https://administrador.nortedesantander.gov.co/wp-content/uploads/2023/11/BALANCE-DE-GESTION-2020-2023-SECRETARIA-DE-AGUA-POTABLE-Y-SANEAMIENTO-BASICO.pdf' },
  { id: 9, label: 'Cúcuta Nuestra — Río Pamplonita: nacimiento, recorrido y cuenca', url: 'https://cucutanuestra.com/temas/geografia/rio_pamplonita_.htm' },
  { id: 10, label: 'Wikipedia — Pamplonita River (longitud de 155 km) [verificar]', url: 'https://en.wikipedia.org/wiki/Pamplonita_River' },
  { id: 11, label: 'Revista Boletín de Ciencias de la Tierra (UNAL) — Pamplona en zona de amenaza sísmica alta (Aa 0,30; Av 0,25) [verificar]', url: 'https://revistas.unal.edu.co/index.php/rbct/article/download/85411/87703?inline=1' },
  { id: 12, label: 'SGC — Sistema de consulta de la amenaza sísmica de Colombia', url: 'https://amenazasismica.sgc.gov.co/portal/sites/' },
  { id: 13, label: 'SGC — El devastador sismo de Cúcuta cumple 150 años', url: 'https://www2.sgc.gov.co/Noticias/Paginas/El-devastador-sismo-de-Cucuta-cumple-150-anos.aspx' },
  { id: 14, label: 'El Tiempo — Los seis terremotos más fuertes registrados en Colombia', url: 'https://www.eltiempo.com/vida/ciencia/estos-son-los-seis-terremotos-mas-fuertes-que-se-han-registrado-en-colombia-738263' },
  { id: 15, label: 'La Opinión — Emergencias por lluvias en Norte de Santander', url: 'https://laopinion.co/region/emergencias-por-lluvias-en-norte-de-santander-dejan-vias-cerradas-alertas-y-riesgo-en-varios' },
  { id: 16, label: '724 Noticias — Alerta máxima: río Pamplonita en niveles críticos (abril de 2026)', url: 'https://724noticias.com.co/2026/04/26/alerta-maxima-en-norte-de-santander-rio-pamplonita-en-niveles-criticos-por-lluvias/' },
  { id: 17, label: 'La Opinión — ¿Por qué se está «abriendo» la tierra en Norte de Santander?', url: 'https://laopinion.co/premium/region/por-que-se-esta-abriendo-la-tierra-en-norte-de-santander' },
  { id: 18, label: 'Britannica — Pamplona, Colombia (altitud 2287 m; fundación en 1549)', url: 'https://britannica.com/place/Pamplona-Colombia' },
  { id: 19, label: 'NASA POWER (MERRA-2), procesado en la plataforma: data/pamplona-nasa-power.json', url: 'https://power.larc.nasa.gov/' },
]

function Ref({ ids }: { ids: number[] }) {
  return <sup className="ctx-ref">{ids.map((id, index) => <span key={id}>{index ? ',' : ''}<a href={`#fuente-${id}`} onClick={(event) => { event.preventDefault(); document.getElementById(`fuente-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }) }}>{id}</a></span>)}</sup>
}

const facts = [
  { icon: Mountain, value: '≈ 2300 m', label: 'Altitud de la cabecera', note: <>Las fuentes dan 2200 – 2340 m; la estación ISER del IDEAM está a 2340 m<Ref ids={[6, 18]} />. El DTM urbano de la plataforma va de 2182 a 2748 m.</> },
  { icon: Waves, value: '≈ 36 km²', label: 'Cuenca del Pamplonita a la salida de la ciudad', note: <>Plataforma: D8 sobre el DEM municipal (36,1 km²) y Global Watershed / MERIT-Hydro (36,4 km²).</> },
  { icon: CloudRain, value: '≈ 1180 mm/año', label: 'Lluvia regional, régimen bimodal', note: <>Reanálisis NASA POWER 1981-2025 (celda de ~55 × 69 km): picos en abril-mayo y octubre-noviembre<Ref ids={[19, 6]} />. No reemplaza las estaciones IDEAM.</> },
  { icon: ShieldAlert, value: 'Alta', label: 'Amenaza sísmica (NSR-10)', note: <>Aa = 0,30 y Av = 0,25 según fuente secundaria<Ref ids={[11]} /> [verificar en el Apéndice A-4 o en el SGC<Ref ids={[12]} />].</> },
]

const flow = [
  { title: 'Páramo y cuenca alta', text: 'Nacimiento del Pamplonita (~3000 – 3300 m)' },
  { title: 'Laderas empinadas', text: 'Roca metamórfica fracturada y suelos residuales' },
  { title: 'Ciudad compacta', text: 'Techos y calles impermeables concentran el agua' },
  { title: 'Quebradas urbanas', text: 'El Escorial, Monteadentro → río Pamplonita' },
  { title: 'Aguas abajo', text: 'Acueductos de Pamplonita, Chinácota, Los Patios, Cúcuta…' },
]

export default function ContextPage({ onStart }: { onStart: (page: 'panel' | 'ciudad' | 'territorio') => void }) {
  return <div className="ctx">
    <section className="ctx-hero card">
      <div className="ctx-hero-text">
        <span className="ctx-kicker">Introducción · Contexto del proyecto</span>
        <h2>Una ciudad en la cabecera de una cuenca andina</h2>
        <p>
          Pamplona (Norte de Santander) se fundó en 1549 en el valle del Espíritu Santo, rodeado de cerros<Ref ids={[18]} />.
          Está a unos 2300 m de altitud, a pocos kilómetros del nacimiento del río Pamplonita, que la atraviesa y sigue cerca de 155 km
          hasta el río Zulia, en la gran cuenca del Catatumbo, que drena al lago de Maracaibo<Ref ids={[9, 10, 5]} />.
          Lo que pasa con la lluvia en Pamplona es, literalmente, el comienzo de la historia hídrica de buena parte del departamento.
        </p>
        <div className="ctx-actions">
          <button type="button" className="button button-primary" onClick={() => onStart('panel')}>Ir al panel de simulación <ArrowRight size={15} /></button>
          <button type="button" className="button" onClick={() => onStart('ciudad')}>Ver la ciudad en 3D</button>
          <button type="button" className="button" onClick={() => onStart('territorio')}>Delimitar una cuenca</button>
        </div>
      </div>
      <svg className="ctx-hero-art" viewBox="0 0 320 180" aria-hidden="true">
        <defs>
          <linearGradient id="ctx-sky" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="var(--water-100)" /><stop offset="1" stopColor="transparent" /></linearGradient>
          <linearGradient id="ctx-hill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#5f9c78" /><stop offset="1" stopColor="#2f6b55" /></linearGradient>
        </defs>
        <rect width="320" height="180" fill="url(#ctx-sky)" />
        {Array.from({ length: 14 }, (_, k) => <line key={k} className="ctx-drop" x1={20 + k * 21} y1={8 + (k % 3) * 6} x2={16 + k * 21} y2={22 + (k % 3) * 6} style={{ animationDelay: `${(k % 5) * 0.25}s` }} />)}
        <path d="M0 150 L40 70 L80 105 L120 52 L160 112 L200 60 L245 98 L285 58 L320 120 L320 180 L0 180 Z" fill="url(#ctx-hill)" opacity=".9" />
        <path d="M0 165 C70 150 110 168 160 150 C210 132 250 160 320 142 L320 180 L0 180 Z" fill="#c9bfae" opacity=".95" />
        {Array.from({ length: 10 }, (_, k) => <rect key={k} x={118 + k * 9} y={142 - (k % 3) * 4} width="7" height={10 + (k % 3) * 4} fill="#8e7e6c" />)}
        <path className="ctx-river" d="M0 170 C60 160 110 176 160 162 C215 148 255 172 320 156" />
      </svg>
    </section>

    <div className="ctx-facts">
      {facts.map(({ icon: Icon, value, label, note }) => <article className="card ctx-fact" key={label}>
        <span className="kpi-icon"><Icon size={18} /></span>
        <b>{value}</b><h3>{label}</h3><p>{note}</p>
      </article>)}
    </div>

    <section className="card ctx-section">
      <div className="card-heading"><div className="card-title"><span className="inline-icon"><Droplets size={18} /></span><div><h2>El recorrido del agua</h2><p>Esquema conceptual (no a escala)</p></div></div></div>
      <ol className="ctx-flow">
        {flow.map((step, index) => <li key={step.title}><span className="ctx-flow-n">{index + 1}</span><b>{step.title}</b><small>{step.text}</small></li>)}
      </ol>
    </section>

    <div className="ctx-grid">
      <section className="card ctx-section">
        <div className="card-heading"><div className="card-title"><span className="inline-icon"><Waves size={18} /></span><div><h2>Hidrología</h2><p>El río Pamplonita y su cuenca</p></div></div></div>
        <div className="panel-body ctx-text">
          <p><b>Nacimiento.</b> El Pamplonita nace entre 3000 y 3300 m, en el páramo de Fontibón, cerro de Altogrande, cerca de Pamplona; las fuentes no coinciden en la altitud exacta<Ref ids={[9, 10]} />. Baja por un valle estrecho y profundo, donde los deslizamientos sobre el cauce son frecuentes y aportan sedimento que llega hasta Cúcuta<Ref ids={[9, 7]} />.</p>
          <p><b>Agua para la región.</b> La vertiente del Pamplonita alimenta los acueductos de Pamplona, Pamplonita, Herrán, Chinácota, Bochalema, Los Patios, Villa del Rosario y Cúcuta<Ref ids={[8]} />. Pamplona es además el primer centro urbano que vierte aguas residuales al río<Ref ids={[9]} />: lo que se decide en la cabecera repercute aguas abajo.</p>
          <p><b>Lluvia.</b> El régimen es bimodal, controlado por el paso de la Zona de Convergencia Intertropical: llueve más en abril-mayo y en octubre-noviembre<Ref ids={[6]} />. En la cuenca la lluvia anual va de unos 900 mm en el valle seco a unos 2700 mm en el norte<Ref ids={[5]} />. Para Pamplona, el reanálisis da cerca de 1180 mm/año<Ref ids={[19]} />. Sirve como contexto, pero suaviza los aguaceros convectivos cortos que son justamente los que generan las crecientes urbanas.</p>
          <p><b>Crecientes recientes.</b> En abril de 2026 se declaró alerta máxima en la cuenca del Pamplonita; entre los municipios afectados se reportó Pamplona<Ref ids={[16]} />. La prensa regional también ha descrito arroyos que se formaron en el casco urbano e inundaron barrios principales<Ref ids={[15]} />.</p>
        </div>
      </section>

      <section className="card ctx-section">
        <div className="card-heading"><div className="card-title"><span className="inline-icon"><Layers size={18} /></span><div><h2>Geología</h2><p>Macizo de Santander y Cuña de Pamplona</p></div></div></div>
        <div className="panel-body ctx-text">
          <p><b>Rocas antiguas.</b> Pamplona está sobre el Macizo de Santander, un bloque de rocas ígneas y metamórficas. Las más antiguas son precámbricas (Neis de Bucaramanga: neis, esquisto y migmatita). Se suman los metasedimentos de la Formación Silgará (esquistos verdes y filitas), ortoneises y la Formación Floresta, del Devónico<Ref ids={[1, 4]} />.</p>
          <p><b>Tectónica activa.</b> La zona pertenece a la llamada Cuña o Indentor de Pamplona, deformada por cabalgamientos. Entre sus estructuras están la Falla de Chitagá-Pamplona y el sistema Pamplona-Las Mercedes<Ref ids={[2, 3]} />. Según el Boletín Geológico, el levantamiento del macizo continúa hasta hoy<Ref ids={[1]} />.</p>
          <p><b>Sismos.</b> El terremoto de Cúcuta del 18 de mayo de 1875 causó daños considerables en Pamplona<Ref ids={[13, 14]} />. Una fuente secundaria ubica a la ciudad en zona de amenaza sísmica alta<Ref ids={[11]} />.</p>
          <p><b>Qué implica para el agua.</b> Las rocas metamórficas fracturadas, con suelos residuales sobre laderas empinadas, infiltran poco cuando se saturan. Por eso la escorrentía es rápida, y los movimientos en masa aparecen cuando las lluvias son intensas y prolongadas<Ref ids={[17]} />. Esto es una inferencia general a partir de la geología regional: no reemplaza un estudio geotécnico local.</p>
        </div>
      </section>
    </div>

    <section className="card ctx-section ctx-why">
      <div className="card-heading"><div className="card-title"><span className="inline-icon"><BookOpen size={18} /></span><div><h2>¿Por qué modelar Pamplona y por qué es un caso particular?</h2><p>Lo que hace distinta a la ciudad y cómo responde cada módulo de la plataforma</p></div></div></div>
      <div className="panel-body">
        <table className="ctx-table">
          <thead><tr><th scope="col">Rasgo de Pamplona</th><th scope="col">Consecuencia hidrológica</th><th scope="col">Respuesta de la plataforma</th></tr></thead>
          <tbody>
            <tr><th scope="row">Ciudad en la cabecera de la cuenca (~36 km² a la salida urbana)</th><td>Cuenca pequeña con tiempos de concentración cortos: la creciente llega en minutos, no en días.</td><td>Hidrología de evento: método racional y SCS-CN con tiempo de concentración y duración explícitos (<i>Escorrentía</i>).</td></tr>
            <tr><th scope="row">Relieve extremo: unos 1300 a 4270 m en el DEM regional de la plataforma; laderas empinadas</th><td>La pendiente gobierna hacia dónde y a qué velocidad corre el agua.</td><td>DTM IGAC de 4 m en la cabecera, direcciones D8 y delimitación de cuencas desde cualquier punto (<i>Territorio</i>).</td></tr>
            <tr><th scope="row">Casco urbano compacto: 49 % impermeable y CN medio de 84,6 en la malla de simulación</th><td>Techos y calles convierten la lluvia en escorrentía y las vías funcionan como canales hacia las quebradas El Escorial y Monteadentro.</td><td>Simulación lluvia-escorrentía sobre la ciudad real, celda a celda (<i>Ciudad 3D</i> y mapa 2D).</td></tr>
            <tr><th scope="row">Lluvia bimodal y aguaceros convectivos; pocas estaciones con serie larga</th><td>El dato de lluvia es la mayor incertidumbre; el reanálisis no sirve para IDF.</td><td>Thiessen, isoyetas e IDW con estaciones importadas; NASA POWER solo como contexto, rotulado (<i>Precipitación</i>).</td></tr>
            <tr><th scope="row">Expansión urbana y pérdida de cobertura en la cuenca alta</th><td>Más superficie impermeable eleva el caudal pico y el volumen escurrido.</td><td>Escenarios de urbanización, impermeabilización y recuperación vegetal (<i>Escenarios</i>).</td></tr>
            <tr><th scope="row">Lo que pasa en Pamplona afecta acueductos aguas abajo</th><td>Las decisiones locales tienen efecto regional.</td><td>Resultados exportables (CSV, GeoJSON, GeoPackage, informe) para planificación y POMCA.</td></tr>
          </tbody>
        </table>
        <div className="notice"><ShieldAlert size={17} /><div>
          <b>Alcance.</b> La plataforma estima la respuesta hidrológica de un evento: cuánta lluvia escurre, por dónde corre y con qué caudal pico.
          No es un modelo hidráulico 2D de inundación, ni un estudio de amenaza por movimientos en masa o sismo. Esos estudios los exige el
          Decreto 1807 de 2014 (compilado en el Decreto 1077 de 2015) para el ordenamiento territorial. Los valores de diseño deben salir de las
          curvas IDF de estaciones IDEAM y del período de retorno que fija la Resolución 0330 de 2017.
        </div></div>
      </div>
    </section>

    <ClimateContext />

    <section className="card ctx-section">
      <div className="card-heading"><div className="card-title"><span className="inline-icon"><BookOpen size={18} /></span><div><h2>Fuentes</h2><p>Los datos marcados [verificar] vienen de fuentes secundarias</p></div></div></div>
      <ol className="ctx-sources">
        {sources.map((source) => <li key={source.id} id={`fuente-${source.id}`}><a href={source.url} target="_blank" rel="noopener noreferrer">{source.label}</a></li>)}
      </ol>
    </section>
  </div>
}

import { useEffect, useMemo, useState } from 'react'
import katex from 'katex'
import snapshot from './snapshot.json'
import { AS_OF, DEPLOYED, STATS, NODE_STATUS, STATUS_AS_OF, HISTORY } from './deployment'
import { Reveal, Counter, Source, ThemeToggle, fmtDate } from '../blue/ui'
import SoilFigure from '../blue/SoilFigure'
import { DataChart, ForecastChart } from '../blue/charts'
import { SensorDay, Gallery, LiveWidget } from '../blue/parts'

// Page in two parts: a short overview (why, what was built, where it stands),
// then the technical documentation, numbered.
const SECTIONS = [
  ['intro', 'Intro'],
  ['why', 'Why'],
  ['built', 'What’s built'],
  ['system', '1 System'],
  ['hardware', '2 Hardware'],
  ['firmware', '3 Firmware'],
  ['calibration', '4 Calibration'],
  ['data', '5 Data'],
  ['model', '6 Model'],
  ['history', '7 History'],
  ['next', '8 Next'],
]

const SRC = {
  shmu: 'https://www.teraz.sk/slovensko/shmu-ocakava-do-5-augusta-prehlbeni/981016-clanok.html',
  sme: 'https://www.sme.sk/domov/c/vysoke-teploty-a-nedostatok-zrazok-mali-vplyv-na-povrchovu-aj-podzemnu-vodu',
  konopka: 'https://www.los.sk//asfeu/konopkaJ_2013.pdf',
  lesy: 'https://www.lesy.sk/lesy/media/aktuality/aktuality-tlacove-spravy-novinky/tlacove-spravy/sucasne-sucho-negativne-ovplyvnuje-vitalitu-lesov.html',
  bn: 'https://www.bratislavskenoviny.sk/nasa-tema/51524-novovysadene-stromy-v-hlavnom-meste-vysychaju-preco-je-to-tak',
  ucanr: 'https://ucanr.edu/site/irrigation-and-nutrient-management/soil-moisture-sensors',
  pmc: 'https://pmc.ncbi.nlm.nih.gov/articles/PMC11902337/',
  meteo: 'https://meteotekov.sk/@zajezova',
  fao: 'https://www.fao.org/4/x0490e/x0490e00.htm',
  scipyDE: 'https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.differential_evolution.html',
  repo: 'https://github.com/pravoslavzilka/DryAhead',
}

// Build photos in public/about/foto/: WebP at 640 px (grid) and 1600 px
// (lightbox), metadata stripped. w/h = the 1600 px version.
const FOTO = '/about/foto'
const ph = (name, w, h, caption, alt) => ({ name, w, h, caption, alt, en: { caption, alt } })
const P = {
  batch: ph('boards-first-batch', 1200, 1600, 'The first four boards before wiring', 'Four perfboards on a cutting mat, each with a red ESP32 board and a blue clock module with a coin-cell holder'),
  hand: ph('board-in-hand', 1200, 1600, 'One node board: ESP32, Ra-02 LoRa radio, DS3231 clock', 'Hand holding a perfboard with a red ESP32 board, a blue Ra-02 LoRa module and a blue DS3231 clock module with a coin-cell holder'),
  topBottom: ph('boards-top-and-bottom', 1600, 1200, 'Modules on top, point-to-point wiring underneath', 'Two finished node boards seen from above and one turned over to show blue and black wires on the underside'),
  wiring: ph('board-wiring-underside', 1200, 1600, 'Underside: every connection hand-wired', 'Underside of a 5 × 7 cm perfboard covered in hand-soldered blue and black wires'),
  row: ph('boards-in-a-row', 1200, 1600, 'Five boards ready for testing', 'Five assembled node boards lined up on a dark workbench'),
  bench: ph('node-bench-test', 1200, 1600, 'Bench test on battery with the antenna connected', 'Node board with a red power LED lit, connected to a flat lithium-polymer battery and an antenna cable'),
  boxes: ph('enclosures-with-probes', 1600, 1200, 'Enclosures with the moisture probes fitted', 'Two empty grey junction boxes with a black capacitive soil-moisture probe sticking out through the side of each'),
  open: ph('node-open', 1200, 1600, 'A finished node, opened: board, 3000 mAh battery, antenna gland, probe', 'Open grey box holding the node board and a 3000 mAh battery, with the antenna cable through a gland and the probe below'),
  closed: ph('node-closed', 1200, 1600, 'Closed and ready: only the probe and antenna leave the box', 'Closed grey junction box with the soil probe below it and a whip antenna on a magnetic base'),
  five: ph('five-nodes-ready', 1600, 1200, 'All five nodes, numbered, before deployment', 'Five closed grey node boxes numbered 1 to 5 in a row on a workbench, each with its probe and antenna'),
  sleep: ph('sleep-current-measurement', 1200, 1600, 'Deep-sleep current on the multimeter: 11.74 µA', 'Digital multimeter on the 200 µA range showing 11.74, with test leads going off to a node'),
}
const BUILD_PHOTOS = [P.batch, P.hand, P.topBottom, P.wiring, P.row, P.bench, P.boxes, P.open]

const KINDS = [['field', 'Field'], ['data', 'Data'], ['model', 'Model'], ['fault', 'Fault'], ['fix', 'Fix']]

const pp = (v) => Math.abs(v).toFixed(0)
const fmtInt = (n) => n.toLocaleString('en-GB')
const f1 = (v) => (v == null ? '–' : v.toFixed(1))
const d = (iso, opts = { day: 'numeric', month: 'short' }) => fmtDate(iso, opts, 'en')
const dLong = (iso) => d(iso, { day: 'numeric', month: 'long', year: 'numeric' })
const WETTING_LABEL = { none: 'none (no rain signal)', linear: 'linear', threshold: 'fixed threshold', store: 'top-layer store' }

function useActiveSection() {
  const [active, setActive] = useState(SECTIONS[0][0])
  useEffect(() => {
    const els = SECTIONS.map(([id]) => document.getElementById(id)).filter(Boolean)
    const io = new IntersectionObserver((entries) => {
      const vis = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)
      if (vis[0]) setActive(vis[0].target.id)
    }, { rootMargin: '-45% 0px -50% 0px' })
    els.forEach((el) => io.observe(el))
    return () => io.disconnect()
  }, [])
  return active
}

function Nav() {
  const active = useActiveSection()
  useEffect(() => {
    document.querySelector(`.nav-links a[href="#${active}"]`)?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [active])
  return (
    <nav className="nav" aria-label="Page sections">
      <div className="wrap nav-inner">
        <a className="brand" href="#intro">
          <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M12 2c3.5 4.8 6 8.4 6 11.5A6 6 0 0 1 6 13.5C6 10.4 8.5 6.8 12 2Z" fill="var(--water)" />
            <path d="M9 15.5c1.5 1.6 4.5 1.6 6 0" stroke="var(--card)" strokeWidth="1.6" fill="none" strokeLinecap="round" />
          </svg>
          DryAhead
        </a>
        <div className="nav-links">
          {SECTIONS.map(([id, label]) => (
            <a key={id} href={`#${id}`} className={active === id ? 'active' : ''} aria-current={active === id ? 'true' : undefined}>{label}</a>
          ))}
        </div>
        <ThemeToggle />
      </div>
    </nav>
  )
}

function BackToTop() {
  const [show, setShow] = useState(false)
  useEffect(() => {
    const on = () => setShow(window.scrollY > 900)
    window.addEventListener('scroll', on, { passive: true })
    return () => window.removeEventListener('scroll', on)
  }, [])
  return (
    <a href="#intro" className={`icon-btn to-top ${show ? 'show' : ''}`} aria-label="Back to top" tabIndex={show ? 0 : -1}>
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true"><path d="M6 14l6-6 6 6" strokeLinecap="round" strokeLinejoin="round" /></svg>
    </a>
  )
}

function StatCard({ value, sub, children, sources = [] }) {
  return (
    <Reveal className="card">
      <div className="stat">{value}</div>
      <div className="stat-sub">{sub}</div>
      <p style={{ margin: 0 }}>{children}</p>
      {sources.map(([href, label]) => <Source key={href} href={href}>{label}</Source>)}
    </Reveal>
  )
}

/** One photo with a caption; the image links to the 1600 px version. */
function Figure({ photo, eager = false, className = '' }) {
  const base = `${FOTO}/${photo.name}`
  return (
    <figure className={`photo ${className}`}>
      <a href={`${base}-1600.webp`} target="_blank" rel="noopener noreferrer" aria-label={`Open full size: ${photo.caption}`}>
        <img
          src={`${base}-1600.webp`}
          srcSet={`${base}-640.webp 640w, ${base}-1600.webp 1600w`}
          sizes="(min-width: 880px) 480px, 100vw"
          alt={photo.alt}
          width={photo.w}
          height={photo.h}
          loading={eager ? 'eager' : 'lazy'}
          decoding="async"
        />
      </a>
      <figcaption>{photo.caption}</figcaption>
    </figure>
  )
}

/** LaTeX via KaTeX, rendered once per expression. Only fixed strings from this file go in. */
function Tex({ children, block = false }) {
  const html = useMemo(() => katex.renderToString(children, { displayMode: block, throwOnError: false }), [children, block])
  return block
    ? <div className="tex" dangerouslySetInnerHTML={{ __html: html }} />
    : <span dangerouslySetInnerHTML={{ __html: html }} />
}

function DocHead({ n, title, children }) {
  return (
    <Reveal className="narrow">
      <div className="eyebrow">Technical documentation · {n}</div>
      <h2>{title}</h2>
      {children}
    </Reveal>
  )
}

export default function App() {
  const f = snapshot.findings
  const m = snapshot.models
  const storm = f.storm_0715
  const dry = f.dry_spell_0724_0816
  const dryDrops = Object.values(dry.change_pp).filter((v) => v != null).map((v) => Math.abs(v))
  const rate = (100 * STATS.slots) / STATS.expected_slots
  const modelNodes = Object.keys(m.drying)
  const horizons = ['1', '3', '7', '14'].filter((h) => modelNodes.some((n) => m.drying[n].validation_counts[h]))
  const cal = STATS.nodes.filter((n) => n.air != null)
  const spans = cal.map((n) => n.air - n.water)
  const airs = cal.map((n) => n.air)

  return (
    <>
      <a className="skip" href="#content">Skip to content</a>
      <Nav />
      <main id="content">
        {/* ============================ OVERVIEW ============================ */}
        <section id="intro" className="hero">
          <div className="wrap hero-grid">
            <div>
              <span className="badge">In the field since {dLong(DEPLOYED)}</span>
              <h1 style={{ marginTop: 16 }}>DryAhead: local soil-moisture monitoring and drought forecasting</h1>
              <p className="lead">
                Water young trees when the soil really needs it, not by guesswork, and see a dry spell coming
                days before the plants feel it.
              </p>
              <p>
                DryAhead is five home-built soil-moisture sensors on a family plot near Zvolen in central Slovakia.
                Every 20 minutes each node measures moisture at the roots and sends it by long-range radio to a
                base station and on to a live dashboard. For three of the spots, a physics-based model fitted to
                each node’s own data estimates when they will reach plant stress. The boards, enclosures, firmware, database, web
                and model were designed, built and programmed by one person.
              </p>
              <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginTop: 20 }}>
                <a className="btn" href="#system">Read the technical docs</a>
                <a className="btn ghost" href="/">Open the live dashboard</a>
              </div>
            </div>
            <SoilFigure />
          </div>
          <div className="wrap">
            <dl className="facts" aria-label="Project in numbers">
              <div><dt>Nodes built</dt><dd>5</dd></div>
              <div><dt>Days in the field</dt><dd>{STATS.days}</dd></div>
              <div><dt>Readings stored</dt><dd>{fmtInt(STATS.readings)}</dd></div>
              <div><dt>Sleep current</dt><dd>11.7 µA</dd></div>
              <div><dt>Probe depth</dt><dd>10 cm</dd></div>
            </dl>
          </div>
        </section>

        <section id="why" className="alt">
          <div className="wrap">
            <Reveal className="narrow">
              <div className="eyebrow">Why</div>
              <h2>Drought comes back every summer</h2>
              <p className="lead">
                On our land we keep sheep and plant trees. Every year the dry spells come back and last longer. Young
                trees die first, and the water to save them comes from wells that are drying up too.
              </p>
            </Reveal>
            <div className="grid grid-3" style={{ marginTop: 24 }}>
              <StatCard value={<Counter to={93} suffix=" %" />} sub="of Slovakia in soil drought" sources={[[SRC.shmu, 'SHMÚ via TASR (teraz.sk)']]}>
                At the end of July 2026, 93 % of the country was in soil drought, from incipient to extreme. Extreme
                drought down to one metre covered <b><Counter to={38} suffix=" %" /></b>, including the Hron region
                around Zvolen.
              </StatCard>
              <StatCard value="↓" sub="Falling groundwater" sources={[[SRC.sme, 'sme.sk']]}>
                In summer 2026, minimum groundwater levels and spring yields were undercut, and reserves are
                refilling more slowly.
              </StatCard>
              <StatCard value={<><Counter to={21} />–<Counter to={38} suffix=" %" /></>} sub="Young trees die first" sources={[[SRC.konopka, 'los.sk (Konôpka, 2013)'], [SRC.lesy, 'Lesy SR']]}>
                Seedling losses in Slovak forest renewal have averaged 21–38 % per decade since 1951. In the dry
                year 2022, one forest district estimated up to <b><Counter to={90} suffix=" %" /></b> losses from
                autumn planting.
              </StatCard>
            </div>
            <Reveal className="narrow">
              <blockquote className="callout">
                Watering blindly “just in case” takes water that is missing elsewhere. Watering too late costs the
                trees. What’s missing is the one piece of information that says when the right time is, and that
                information is in the soil, not on its surface.
              </blockquote>
              <p className="small muted">
                Research on sensor-based irrigation reports water savings of 10–16 % for strawberries and almonds
                without yield loss, and 28.8 % in a field trial with low-cost sensors.
                <Source href={SRC.ucanr}>UC ANR</Source> <Source href={SRC.pmc}>PMC11902337</Source>
              </p>
            </Reveal>
          </div>
        </section>

        <section id="built">
          <div className="wrap">
            <Reveal className="narrow">
              <div className="eyebrow">What’s built</div>
              <h2>Four parts, one person</h2>
            </Reveal>
            <div className="grid grid-2" style={{ marginTop: 16 }}>
              <Reveal className="card">
                <h3>Sensor nodes</h3>
                <p style={{ margin: 0 }}>
                  Hand-wired ESP32 boards with a LoRa radio, a real-time clock and a capacitive moisture probe, in
                  plastic boxes with a 3000 mAh battery. They sleep at 11.7 µA and wake for a moment every 20 minutes.
                </p>
              </Reveal>
              <Reveal className="card">
                <h3>Radio link and base station</h3>
                <p style={{ margin: 0 }}>
                  433 MHz LoRa reaches across the plot with no mobile signal or Wi-Fi. An always-on base station
                  collects the readings and uploads them to a Supabase (Postgres) database.
                </p>
              </Reveal>
              <Reveal className="card">
                <h3>Live dashboard</h3>
                <p style={{ margin: 0 }}>
                  A React web app showing each spot’s drought status, estimated water content, history and the
                  drought forecast.
                </p>
              </Reveal>
              <Reveal className="card">
                <h3>Drought forecast</h3>
                <p style={{ margin: 0 }}>
                  Two small physical models per node, one for drying and one for wetting by rain, fitted to the
                  measurements and to a weather station next to the land. They estimate how many days remain until
                  plant stress: a model estimate, not yet checked against the plants themselves.
                </p>
              </Reveal>
            </div>
            <Reveal className="narrow" style={{ marginTop: 24 }}>
              <h3>Where it stands</h3>
              <p>
                Five nodes went into the ground on {dLong(DEPLOYED)}. Over the summer they recorded a 24-day drought
                and the storms that ended it. Two nodes failed from build faults and were rebuilt into one. The
                drying model beats simple baselines a week ahead and runs live on the dashboard. In November the
                probes were calibrated against oven-dried soil on the bench, and the dashboard now shows estimated
                water content.
              </p>
              <p className="notice">
                <b>Current status:</b> the nodes were taken out of the meadows in November so the land could be
                worked, and they are now being rebuilt for the next season. Everything they recorded until then is
                in the database and on this page.
              </p>
            </Reveal>
          </div>
        </section>

        {/* ===================== TECHNICAL DOCUMENTATION ===================== */}
        <div className="doc-band" role="presentation">
          <div className="wrap">
            <div className="eyebrow" style={{ color: 'inherit', opacity: 0.8 }}>Part two</div>
            <h2 style={{ margin: 0 }}>Technical documentation</h2>
            <ol className="doc-toc">
              {SECTIONS.slice(3).map(([id, label]) => (
                <li key={id}><a href={`#${id}`}>{label.replace(/^\d+ /, '')}</a></li>
              ))}
            </ol>
          </div>
        </div>

        {/* 1. System */}
        <section id="system">
          <div className="wrap">
            <div className="two-col">
              <DocHead n={1} title="System overview">
                <p>
                  Nodes are buried at the roots of young trees at five spots within 500 m. Each one measures, logs
                  the reading to its own flash, sends it by LoRa and goes back to sleep. The base station listens all
                  the time, saves each message, then uploads it over Wi-Fi to Supabase. The dashboard and this page
                  read from there. Every 2 hours a node also listens briefly, so the station can set its clock or ask
                  for readings it missed.
                </p>
              </DocHead>
              <Figure photo={P.five} className="hero-photo" />
            </div>
            <Reveal style={{ marginTop: 24 }}>
              <h3>How the data travels</h3>
              <div className="flow">
                <div className="flow-box"><b>Node in the soil</b>measures moisture and temperature, saves to its flash</div>
                <div className="flow-box"><b>LoRa radio, 433 MHz</b>a short text message in the node’s own time slot</div>
                <div className="flow-box"><b>Base station</b>always on; saves first, then uploads</div>
                <div className="flow-box"><b>Supabase (Postgres)</b>over Wi-Fi and the internet</div>
                <div className="flow-box"><b>Web</b>dashboard, forecast and this page</div>
              </div>
            </Reveal>
            <Reveal style={{ marginTop: 32 }}>
              <h3>20 minutes in the life of a node</h3>
              <SensorDay />
            </Reveal>
          </div>
        </section>

        {/* 2. Hardware */}
        <section id="hardware" className="alt">
          <div className="wrap">
            <DocHead n={2} title="Hardware and build">
              <p>
                Each node is built from off-the-shelf modules on a 5 × 7 cm perfboard, wired by hand underneath.
                The modules sit on pin headers, so a faulty part can be swapped without desoldering. That’s how node
                3’s board now runs node 2.
              </p>
            </DocHead>
            <div className="two-col" style={{ marginTop: 20 }}>
              <Reveal className="card">
                <h3>Parts per node</h3>
                <div className="table-scroll">
                  <table>
                    <thead><tr><th>Part</th><th>Role</th></tr></thead>
                    <tbody>
                      <tr><td>LaskaKit ESP32-DevKit</td><td>Microcontroller, Li-Po charger, USB-C</td></tr>
                      <tr><td>Ai-Thinker Ra-02 (Semtech SX1278)</td><td>LoRa radio, 433 MHz</td></tr>
                      <tr><td>DS3231 + CR2032 cell</td><td>Clock for wake-up slots and timestamps; also gives temperature</td></tr>
                      <tr><td>Capacitive Soil Moisture Sensor v2.0</td><td>Moisture probe at 10 cm depth, analog output to GPIO34</td></tr>
                      <tr><td>Li-Po 3.7 V, 3000 mAh</td><td>Battery (11.1 Wh)</td></tr>
                      <tr><td>433 MHz whip antenna</td><td>Magnetic base, cable out through a gland</td></tr>
                      <tr><td>Plastic junction box</td><td>Electronics housing; probe through the side wall</td></tr>
                    </tbody>
                  </table>
                </div>
                <p className="small muted" style={{ margin: '10px 0 0' }}>
                  In the field the boxes sit in DN160 sewer-pipe housings (see the field photos in section 5).
                </p>
              </Reveal>
              <Reveal className="card">
                <h3>Power: 11.7 µA asleep</h3>
                <p>
                  The ESP32 is in deep sleep almost all the time. One switched pin (GPIO2) powers a separate 3.3 V
                  rail for the radio, the probe and the clock module, and cuts it before sleep. The I²C lines are
                  driven low first, so no current leaks into the unpowered clock. Before cutting power the node reads
                  the clock and works out exactly how long to sleep until its next slot.
                </p>
                <p style={{ margin: 0 }}>
                  Measured on the bench: <b>11.74 µA</b> in deep sleep, inside the 11–12 µA budget.
                </p>
              </Reveal>
            </div>
            <Reveal style={{ marginTop: 28 }}>
              <h3>From boards to finished nodes</h3>
              <Gallery photos={BUILD_PHOTOS} dir={FOTO} />
            </Reveal>
            <div className="grid grid-2" style={{ marginTop: 28 }}>
              <Figure photo={P.closed} />
              <Figure photo={P.sleep} />
            </div>
            <Reveal className="narrow" style={{ marginTop: 24 }}>
              <h3>What the field taught about the build</h3>
              <ul className="clean">
                <li><b>Solder joints.</b> A bad joint kept node 2’s ESP32 out of deep sleep, so it drained its battery in weeks.</li>
                <li><b>Sealing.</b> Water droplets got into node 3’s antenna chamber and cut its radio link. The board survived and now runs node 2.</li>
                <li><b>Heat.</b> Node 3’s clock module started failing in late-July heat and stopped timestamping readings.</li>
              </ul>
              <p>The next build gets sealed IP67 boxes with gasketed glands and an assembly check before deployment.</p>
            </Reveal>
          </div>
        </section>

        {/* 3. Firmware */}
        <section id="firmware">
          <div className="wrap">
            <DocHead n={3} title="Firmware and radio">
              <p>
                C++ on the Arduino framework, one sketch for the nodes and one for the base station. The nodes send
                raw sensor values only; everything else (calibration, filtering, modelling) happens in the cloud,
                where it can be changed without touching hardware in the field.
              </p>
            </DocHead>
            <div className="grid grid-2" style={{ marginTop: 16 }}>
              <Reveal className="card">
                <h3>Time slots</h3>
                <p>
                  Each node wakes at its own minute in the 20-minute cycle, 4 minutes apart, so two radios never
                  talk at once: node 1 at :04, :24 and :44, node 2 at :08, node 3 at :12, node 4 at :16 and node 5 on
                  the hour. The DS3231 keeps the schedule across deep sleep.
                </p>
              </Reveal>
              <Reveal className="card">
                <h3>Message</h3>
                <p>A short line of text, one per reading:</p>
                <div className="eq">{`node_id,raw,temperature,epoch,L:<0|1>
e.g.  4,2252,4.25,1793531760,L:0`}</div>
                <p className="small muted" style={{ margin: 0 }}>
                  <code>L:1</code> means “I’m listening for 3 seconds now.” A binary packet format with a version
                  number is planned.
                </p>
              </Reveal>
              <Reveal className="card">
                <h3>Nothing gets lost</h3>
                <p style={{ margin: 0 }}>
                  Every reading is written to on-board flash (LittleFS) before it’s sent. On every 6th transmission
                  (every 2 hours) the node listens for 3 s. The station can then answer with <code>TIME:</code> to
                  correct the clock, or <code>GETDATA:</code> to have missed readings resent in batches of about five.
                  When node 3’s radio failed, its full log (10,075 readings) could still be read out over USB.
                </p>
              </Reveal>
              <Reveal className="card">
                <h3>Radio link</h3>
                <p style={{ margin: 0 }}>
                  433 MHz LoRa over up to 500 m of meadow and forest edge. Median signal at the base station is
                  −94 to −100 dBm per node. That’s weak but steady, and no outage so far has come from the radio
                  itself.
                </p>
              </Reveal>
            </div>
          </div>
        </section>

        {/* 4. Calibration */}
        <section id="calibration" className="alt">
          <div className="wrap">
            <DocHead n={4} title="Sensor calibration">
              <p>
                A capacitive probe gives a raw 12-bit ADC count, not a water content, and on these sensors a higher
                count means drier soil. All modelling runs on raw counts. They are converted to estimated water
                content only for display, because the conversion is not a straight line.
              </p>
            </DocHead>
            <div className="two-col" style={{ marginTop: 20 }}>
              <Reveal className="card">
                <h3>Step 1: two reference readings per probe</h3>
                <p className="small">
                  Each probe was read in open air and fully in water. No two probes read alike: in open air these five
                  differ by {Math.max(...airs) - Math.min(...airs)} counts.
                </p>
                <div className="table-scroll">
                  <table>
                    <caption className="small muted" style={{ captionSide: 'bottom', textAlign: 'left', paddingTop: 6 }}>
                      Raw ADC counts; the span between air and water is {Math.min(...spans)}–{Math.max(...spans)} counts.
                    </caption>
                    <thead><tr><th>Probe</th><th className="num">Air</th><th className="num">Water</th><th className="num">Span</th></tr></thead>
                    <tbody>
                      {cal.map((n) => (
                        <tr key={n.id}><td>Node {n.id}</td><td className="num">{fmtInt(n.air)}</td><td className="num">{fmtInt(n.water)}</td><td className="num">{fmtInt(n.air - n.water)}</td></tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="small muted" style={{ margin: '10px 0 0' }}>
                  Until 25 November the dashboard drew a straight line between these two points and called it
                  0–100 %. The bench run showed that this overstates the water in the soil, so it was replaced.
                </p>
              </Reveal>
              <Reveal className="card">
                <h3>Step 2: a bench run with oven-dried soil</h3>
                <p className="small">
                  On 22 November, 800 ml of oven-dried soil was wetted step by step with 0–212 ml of water, which is
                  0–26.5 % water by volume, while three bench probes read it. One saturating curve, with a shared
                  shape and its own dry point per probe <Tex>{'i'}</Tex>, was fitted to all three:
                </p>
                <Tex block>{String.raw`\text{raw} = r_{0,i} - A\left(1 - e^{-\theta/\tau}\right)`}</Tex>
                <p className="small" style={{ margin: 0 }}>
                  <Tex>{String.raw`\theta`}</Tex> is the water content in % by volume and <Tex>{'r_{0,i}'}</Tex> the
                  probe’s oven-dry reading. A second curve family, <Tex>{String.raw`A\,\theta/(\theta + K)`}</Tex>, was
                  fitted alongside it. Where the two disagree beyond the measured range shows how uncertain the
                  extrapolation is.
                </p>
              </Reveal>
            </div>

            <Reveal className="card" style={{ marginTop: 20 }}>
              <h3>Step 3: from a node’s reading to estimated water content</h3>
              <Tex block>{String.raw`g = \min\!\left(1,\ \max\!\left(0,\ \frac{r_{\text{dry}} - \text{raw}}{r_{\text{dry}} - r_{\text{water}}}\right)\right), \qquad \theta = -\tau \ln\!\left(1 - g\left(1 - e^{-\theta_w/\tau}\right)\right)`}</Tex>
              <p className="small">
                <Tex>{String.raw`r_{\text{dry}} = 3242`}</Tex> counts is the mean oven-dry reading of the three bench
                probes, <Tex>{String.raw`r_{\text{water}}`}</Tex> the node’s own in-water reading,{' '}
                <Tex>{String.raw`\tau = 20.6\,\%`}</Tex> comes from the bench fit, and{' '}
                <Tex>{String.raw`\theta_w = 50\,\%`}</Tex> is the water content assigned to the in-water reading.
              </p>
              <figure className="photo fig">
                <a href="/about/fig/soil-curve-2026-11-22.webp" target="_blank" rel="noopener noreferrer" aria-label="Open full size: bench calibration curves">
                  <img src="/about/fig/soil-curve-2026-11-22.webp" width="2100" height="644" loading="lazy" decoding="async"
                    alt="Three panels, one per bench probe: raw reading falling from about 3200 counts at 0 % to about 2200 at 26.5 % water content, with two fitted curves through the points" />
                </a>
                <figcaption>
                  Bench run, 22 November: raw reading against water content for the three bench probes, with both
                  fitted curves. Yellow (11–17 %) is usable with caution, grey (above 17 %) indicative, dashed beyond
                  the last measured level.
                </figcaption>
              </figure>
              <figure className="photo fig" style={{ marginTop: 16 }}>
                <a href="/about/fig/vwc-conversion.webp" target="_blank" rel="noopener noreferrer" aria-label="Open full size: conversion check and node history">
                  <img src="/about/fig/vwc-conversion.webp" width="1820" height="672" loading="lazy" decoding="async"
                    alt="Left: estimated against true water content on the bench for three methods. Right: box plots of each node's converted history" />
                </a>
                <figcaption>
                  Left: on the bench, the old straight line (orange) overstates the water content, while the fitted
                  curve, tested leave-one-out (blue), follows the truth. Right: each node’s whole history converted to
                  estimated water content.
                </figcaption>
              </figure>
            </Reveal>

            <div className="two-col" style={{ marginTop: 20 }}>
              <Reveal className="card">
                <h3>How far to trust it</h3>
                <table>
                  <thead><tr><th>Water content</th><th>Uncertainty</th></tr></thead>
                  <tbody>
                    <tr><td>0–11 %</td><td>±1 point, measured</td></tr>
                    <tr><td>11–17 %</td><td>±2–4 points, usable with caution</td></tr>
                    <tr><td>17–26.5 %</td><td>±5–10 points, indicative</td></tr>
                    <tr><td>above 26.5 %</td><td>not validated, interpolated to the in-water reading</td></tr>
                  </tbody>
                </table>
                <p className="small muted" style={{ margin: '10px 0 0' }}>
                  Provisional: one soil, three bench probes, one run at room temperature. The bench probes are not
                  the node probes, so carrying the dry point over to the nodes is unverified, and 50 % for the in-water
                  reading is an assumption, not a measurement. Not a certified measurement.
                </p>
              </Reveal>
              <Reveal className="card">
                <h3>In the field</h3>
                <ul className="clean" style={{ margin: 0 }}>
                  <li>
                    <b>Depth:</b> the probes sit at 10 cm, so they see the upper root zone of young trees, not the
                    whole of it.
                  </li>
                  <li>
                    <b>Settling:</b> every probe shifted by 360–830 counts on installation day as the soil closed
                    around it, so the first two days are left out.
                  </li>
                  <li>
                    <b>Daily swing:</b> each probe reads 19–44 counts drier at around 15:00 than at 20:00–22:00, a
                    temperature effect larger than a day’s real drying (3–10 counts). Analysis uses daily medians.
                  </li>
                </ul>
              </Reveal>
            </div>
          </div>
        </section>

        {/* 5. Data */}
        <section id="data">
          <div className="wrap">
            <DocHead n={5} title={`${STATS.days} days of measurements`}>
              <p className="lead">
                By {dLong(AS_OF)} the nodes had stored <b>{fmtInt(STATS.readings)}</b> readings, filling{' '}
                <b>{fmtInt(STATS.slots)}</b> of the 20-minute slots since deployment ({rate.toFixed(0)} %).
              </p>
            </DocHead>

            <Reveal style={{ marginTop: 20 }}><LiveWidget snapshot={snapshot} /></Reveal>

            <Reveal className="card" style={{ marginTop: 20 }}>
              <h3>Estimated soil water content at four spots on the land</h3>
              <DataChart snapshot={snapshot} />
              <p className="small muted" style={{ margin: '8px 0 0' }}>
                In November the nodes were taken out for work on the meadows, so readings from those weeks show the
                nodes being moved and handled, not the soil.
              </p>
            </Reveal>

            <div className="two-col" style={{ marginTop: 20 }}>
              <Reveal className="card">
                <h3>What the data says</h3>
                <ul className="clean">
                  <li>
                    <b>Same rain, completely different response.</b> After the storm of {d('2026-07-15', { day: 'numeric', month: 'long' })}{' '}
                    ({storm.rain_mm} mm), estimated water content rose within a day by {pp(storm.change_pp['3'])} points at node 3,{' '}
                    {pp(storm.change_pp['4'])} at node 4, {pp(storm.change_pp['5'])} at node 5 and only{' '}
                    {pp(storm.change_pp['1'])} at node 1. Spots can differ a lot, though sensors and installation may account for part of it.
                  </li>
                  <li>
                    <b>A good soaking lasts for weeks.</b> At node 4 that storm took the estimate from about{' '}
                    {pp(f.node4_after_storm.before)} % to {pp(f.node4_after_storm.day_after)} %, and 35 days later it
                    was still about {pp(f.node4_after_storm.after_35_days)} %.
                  </li>
                  <li>
                    <b>Light rain never reaches the roots.</b> None of six 1–3 mm rains raised moisture at nodes 4 and
                    5. Over {dry.days} days without rain (24 July to 16 August), the estimate fell by{' '}
                    {Math.round(Math.min(...dryDrops))} to {Math.round(Math.max(...dryDrops))} points.
                  </li>
                </ul>
                <p className="small muted" style={{ margin: 0 }}>Computed from the daily median readings, converted to estimated water content (section 4), and the Zaježová weather station’s rain.</p>
              </Reveal>
              <Reveal className="card">
                <h3>Delivery per node</h3>
                <div className="table-scroll">
                  <table>
                    <caption className="small muted" style={{ captionSide: 'bottom', textAlign: 'left', paddingTop: 6 }}>
                      Share of the {fmtInt(STATS.expected_slots / STATS.nodes.length)} 20-minute slots per node from{' '}
                      {d(DEPLOYED)} to {d(AS_OF)} that have a reading, including the weeks after the nodes were taken out in November. Status
                      as of {d(STATUS_AS_OF)}.
                    </caption>
                    <thead><tr><th>Node</th><th>Status</th><th className="num">Days</th><th className="num">Delivered</th></tr></thead>
                    <tbody>
                      {STATS.nodes.map((n) => (
                        <tr key={n.id}>
                          <td>{n.id}</td>
                          <td className="status"><span className={`pill ${NODE_STATUS[n.id].tone}`}>{NODE_STATUS[n.id].status}</span></td>
                          <td className="num">{n.days}</td>
                          <td className="num"><b>{n.rate.toFixed(1)} %</b></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Reveal>
            </div>

            <Reveal className="narrow" style={{ marginTop: 24 }}>
              <h3>Cleaning the data</h3>
              <ul className="clean">
                <li>Each reading has a unique key (node + measurement time), so a resent message never makes a duplicate row.</li>
                <li>Some messages arrive twice with identical content, nodes sometimes log two readings seconds apart in one slot, and a failing clock writes time zero. All of it is filtered out before modelling: exact duplicates are dropped, and an implausible node timestamp falls back to the time the station received the message.</li>
                <li>Days with fewer than 20 readings (of 72) don’t get a daily value.</li>
              </ul>
            </Reveal>

            <Reveal style={{ marginTop: 28 }}>
              <h3>In the field</h3>
              <Gallery />
            </Reveal>
          </div>
        </section>

        {/* 6. Model */}
        <section id="model" className="alt">
          <div className="wrap">
            <DocHead n={6} title="The drought model">
              <p>
                The question is: if no rain comes, how many days until the soil at this spot is dry enough to stress
                the plants? Instead of a black-box fit, DryAhead uses two small physical models per node. A{' '}
                <b>drying model</b> covers the days between rains, and a <b>wetting model</b> covers what a rain
                does. Splitting them means each is fitted to the part of the data that actually shows its process.
                Both run on nodes {modelNodes.join(', ')}, the ones with a full record since installation.
              </p>
              <p>
                Weather comes from the <a href={SRC.meteo} target="_blank" rel="noopener noreferrer">Zaježová station</a>{' '}
                next to the land, which logs temperature, humidity, wind, solar radiation and rain every minute. From
                these, reference evaporation ET0 is computed with the{' '}
                <a href={SRC.fao} target="_blank" rel="noopener noreferrer">FAO-56 Penman–Monteith</a> equation.
              </p>
            </DocHead>

            <Reveal className="card" style={{ marginTop: 20 }}>
              <h3>The physics it is based on: the FAO-56 root-zone water balance</h3>
              <p className="small">
                The root zone is treated as a bucket. Each day its water deficit <Tex>{'D_r'}</Tex> (mm below field
                capacity) grows with evapotranspiration and shrinks with rain:
              </p>
              <Tex block>{String.raw`D_{r,i} = D_{r,i-1} - \left(P_i - RO_i\right) + K_{s,i}\,K_c\,ET_{0,i} + DP_i`}</Tex>
              <Tex block>{String.raw`TAW = 1000\,(\theta_{FC} - \theta_{WP})\,Z_r, \qquad RAW = p \cdot TAW, \qquad
K_{s} = \begin{cases} 1 & D_r \le RAW \\[4pt] \dfrac{TAW - D_r}{(1-p)\,TAW} & D_r > RAW \end{cases}`}</Tex>
              <p className="small">
                <Tex>{'P'}</Tex> is rain, <Tex>{'RO'}</Tex> runoff, <Tex>{'DP'}</Tex> deep drainage,{' '}
                <Tex>{'K_c'}</Tex> the crop coefficient, <Tex>{'Z_r'}</Tex> root depth and{' '}
                <Tex>{String.raw`\theta_{FC},\ \theta_{WP}`}</Tex> the water content at field capacity and wilting
                point. The stress factor <Tex>{'K_s'}</Tex> bends real drying curves flat as the soil gets dry, which a
                straight-line fit can’t do. The evaporative demand <Tex>{'ET_0'}</Tex> comes from the station’s
                minute data through the Penman–Monteith equation (daily, so soil heat flux <Tex>{'G = 0'}</Tex>):
              </p>
              <Tex block>{String.raw`ET_0 = \frac{0.408\,\Delta\,(R_n - G) + \gamma\,\dfrac{900}{T + 273}\,u_2\,(e_s - e_a)}{\Delta + \gamma\,(1 + 0.34\,u_2)}`}</Tex>
              <p className="small" style={{ margin: 0 }}>
                <Tex>{'R_n'}</Tex> is net radiation, <Tex>{'T'}</Tex> air temperature, <Tex>{'u_2'}</Tex> wind speed,{' '}
                <Tex>{'e_s - e_a'}</Tex> the vapour-pressure deficit, and <Tex>{String.raw`\Delta,\ \gamma`}</Tex>{' '}
                follow from temperature and air pressure. Nothing in this equation is learned. DryAhead splits the
                bucket in two: between rains <Tex>{'P = RO = 0'}</Tex>, so the days without rain are fitted on their
                own (the drying model), and what a rain does is modelled separately (the wetting model).
              </p>
            </Reveal>

            <div className="two-col" style={{ marginTop: 20 }}>
              <Reveal className="card">
                <h3>Drying model, in sensor counts</h3>
                <p className="small">
                  The same balance written for the raw reading <Tex>{'x'}</Tex> (higher = drier), one step per day:
                </p>
                <Tex block>{String.raw`\tilde x_t = \begin{cases} x_t + (x_{fc} - x_t)\left(1 - e^{-1/\tau}\right) & x_t < x_{fc} \\ x_t & \text{otherwise} \end{cases}`}</Tex>
                <Tex block>{String.raw`D_t = \max(\tilde x_t - x_{fc},\, 0), \qquad TAW = x_{wp} - x_{fc}`}</Tex>
                <Tex block>{String.raw`K_{s,t} = \begin{cases} 1 & D_t \le p\,TAW \\[4pt] \max\!\left(0,\ \dfrac{TAW - D_t}{(1-p)\,TAW}\right) & \text{otherwise} \end{cases}`}</Tex>
                <Tex block>{String.raw`x_{t+1} = \min\!\left(\tilde x_t + K_{s,t}\; k\; ET_{0,t},\ x_{wp}\right)`}</Tex>
                <p className="small" style={{ margin: 0 }}>
                  Drainage above field capacity <Tex>{'DP'}</Tex> becomes a time constant <Tex>{String.raw`\tau`}</Tex>.
                  The crop coefficient, root depth and the mm-to-counts scale only ever appear as one product while
                  drying, so they’re folded into a single rate <Tex>{'k'}</Tex> instead of being guessed apart.
                </p>
              </Reveal>
              <Reveal className="card">
                <h3>Wetting model: a store above the probe</h3>
                <p className="small">
                  The soil above the probe holds back up to <Tex>{'s_{top}'}</Tex> mm of rain before any reaches the
                  sensor, and dries between rains. Hour by hour, with rain <Tex>{'R_h'}</Tex>:
                </p>
                <Tex block>{String.raw`O_h = \max\!\left(T_{h-1} + R_h - s_{top},\ 0\right)`}</Tex>
                <Tex block>{String.raw`T_h = \max\!\left(T_{h-1} + R_h - O_h - ET_{0,h},\ 0\right)`}</Tex>
                <p className="small">and the drop in the reading over a rain event <Tex>{'e'}</Tex> is</p>
                <Tex block>{String.raw`\Delta \hat x_e = \min\!\Big(g \sum_{h \in e} O_h,\ \ x_{\text{before},e} - x_{\text{floor}}\Big)`}</Tex>
                <p className="small" style={{ margin: 0 }}>
                  Because the store remembers recent rain, a second shower a day after the first gets through more
                  easily, which is exactly what node 5 did on 20–21 August. Three simpler variants are fitted alongside
                  and the best per node is kept: no response, linear <Tex>{String.raw`\Delta\hat x = g\,P`}</Tex>, and a
                  fixed threshold <Tex>{String.raw`\Delta\hat x = g\,\max(P - s_{top}, 0)`}</Tex>.
                </p>
              </Reveal>
            </div>

            <Reveal className="card" style={{ marginTop: 20 }}>
              <h3>What is learned, and what isn’t</h3>
              <p className="small">
                Each node is fitted on its own. The drying model learns <Tex>{String.raw`\theta = (x_{fc},\, x_{wp},\, p,\, \tau,\, k)`}</Tex>{' '}
                by minimising the error of open-loop simulations over all drying segments <Tex>{'s'}</Tex>:
              </p>
              <Tex block>{String.raw`\hat\theta = \arg\min_{\theta}\ \sqrt{\frac{1}{N}\sum_{s}\sum_{t \in s}\big(\hat x_{s,t}(\theta) - x_{s,t}\big)^2} \quad \text{s.t.}\ \ x_{wp} - x_{fc} \ge 50`}</Tex>
              <p className="small">and the wetting model learns <Tex>{'(g,\\, s_{top})'}</Tex> by least squares over rain events:</p>
              <Tex block>{String.raw`(\hat g, \hat s_{top}) = \arg\min_{g,\, s_{top}}\ \frac{1}{E}\sum_{e}\big(\Delta\hat x_e(g, s_{top}) - \Delta x_e\big)^2`}</Tex>
              <div className="table-scroll" style={{ marginTop: 12 }}>
                <table>
                  <thead><tr><th>Symbol</th><th>Meaning</th><th>Learned?</th><th>How</th></tr></thead>
                  <tbody>
                    <tr><td><Tex>{'x_{fc}'}</Tex></td><td>field capacity: wetter than this, water drains away</td><td><b>yes</b></td><td>differential evolution, within the probe’s calibration range ±200 counts</td></tr>
                    <tr><td><Tex>{'x_{wp}'}</Tex></td><td>wilting point: plants can’t take up more water</td><td><b>yes</b></td><td>same, at least 50 counts drier than <Tex>{'x_{fc}'}</Tex></td></tr>
                    <tr><td><Tex>{'p'}</Tex></td><td>share of available water used before stress starts</td><td><b>yes</b></td><td>0.05–0.95</td></tr>
                    <tr><td><Tex>{String.raw`\tau`}</Tex></td><td>drainage time constant, days</td><td><b>yes</b></td><td>0.1–10 days</td></tr>
                    <tr><td><Tex>{'k'}</Tex></td><td>counts of drying per mm of <Tex>{'ET_0'}</Tex> (absorbs <Tex>{'K_c'}</Tex>, <Tex>{'Z_r'}</Tex>, scale)</td><td><b>yes</b></td><td>0–60 counts/mm</td></tr>
                    <tr><td><Tex>{'s_{top}'}</Tex></td><td>rain held back above the probe, mm</td><td><b>yes</b></td><td>grid search, 0–40 mm in 0.2 mm steps</td></tr>
                    <tr><td><Tex>{'g'}</Tex></td><td>drop in reading per mm that gets through</td><td><b>yes</b></td><td>bounded 1-D search, 0–300 counts/mm</td></tr>
                    <tr><td><Tex>{'ET_0'}</Tex></td><td>evaporative demand, mm/day</td><td>no</td><td>computed from station weather (Penman–Monteith)</td></tr>
                    <tr><td><Tex>{'P,\\ R_h'}</Tex></td><td>rain</td><td>no</td><td>measured at the station, per minute</td></tr>
                    <tr><td><Tex>{'x_{\\text{floor}}'}</Tex></td><td>the probe’s wettest reading</td><td>no</td><td>from calibration and the wettest reading seen</td></tr>
                    <tr><td><Tex>{'x_{\\text{stress}}'}</Tex></td><td>where plant stress starts</td><td>no</td><td>derived: <Tex>{'x_{fc} + p\\,(x_{wp} - x_{fc})'}</Tex></td></tr>
                  </tbody>
                </table>
              </div>
              <p className="small muted" style={{ margin: '10px 0 0' }}>
                So the forecast for each node rests on seven learned numbers: five for drying and two for wetting.
              </p>
            </Reveal>

            <Reveal className="narrow" style={{ marginTop: 28 }}>
              <h3>How the models are trained</h3>
              <ol className="steps-list">
                <li>
                  <b>Daily series.</b> Each node’s raw readings become a daily median on local days, from 1 July
                  (after settling). Days with fewer than 20 readings are left empty.
                </li>
                <li>
                  <b>Drying segments.</b> The record is cut at every wetting, found in the node’s own readings: a drop
                  larger than its daily swing that’s still there a day later. Station rain isn’t used for this, because
                  rain under ~3 mm never reached nodes 4 and 5 and some showers missed the station.
                </li>
                <li>
                  <b>Objective.</b> Each segment is simulated from its first day, open-loop, exactly as a forecast from
                  the latest reading would be. The fit minimises the RMSE against every observed day.
                </li>
                <li>
                  <b>Optimiser.</b> <a href={SRC.scipyDE} target="_blank" rel="noopener noreferrer">Differential
                  evolution</a> (SciPy), a global search. The stress kink makes the error surface non-convex, so
                  gradient descent gets stuck. Bounds keep it physical: <code>x_fc</code> and <code>x_wp</code>{' '}
                  inside the probe’s calibration range ±200, <code>p</code> 0.05–0.95, <code>τ</code> 0.1–10 days,{' '}
                  <code>k</code> 0–60, and the wilting point at least 50 counts drier than field capacity.
                </li>
                <li>
                  <b>Held-out test.</b> A chronological split of the {d(m.fitted_from)} – {d(m.fitted_to)} record: the
                  first 70 % of days for fitting, the last 30 % (from {d(m.validation_from)}) never seen by the
                  optimiser, and never shuffled. Forecasts are started from every held-out day and scored at 1, 3, 7
                  and 14 days ahead, wherever a drying spell is long enough.
                </li>
                <li>
                  <b>Baselines.</b> “Stays the same” (persistence) and “dries at the average rate”. Soil moisture
                  changes slowly, so persistence is hard to beat over a few days. A model that can’t beat it isn’t
                  worth running.
                </li>
                <li>
                  <b>Equifinality check.</b> The fit is rerun from 8 random starts. A parameter whose equally good
                  values spread over more than 10 % of its range is reported as not pinned down by the data.
                </li>
                <li>
                  <b>Wetting.</b> Rain events come from the station’s minute data (rain less than 12 h apart is one
                  event). Each event’s response is measured on a 24-hour rolling median, and models are scored by
                  leave-one-event-out: every event is predicted by a fit that never saw it.
                </li>
              </ol>
            </Reveal>

            <div className="two-col" style={{ marginTop: 24 }}>
              <Reveal className="card">
                <h3>Drying model on held-out days</h3>
                <div className="table-scroll">
                  <table>
                    <caption className="small muted" style={{ captionSide: 'bottom', textAlign: 'left', paddingTop: 6 }}>
                      RMSE in raw sensor counts (lower is better): model / “stays the same”. Counts aren’t comparable
                      between soils or sensors. Forecasts from{' '}
                      {d(m.validation_from)} to {d(m.fitted_to)}; the number of forecasts per cell is small, so treat
                      these as indicative.
                    </caption>
                    <thead><tr><th>Node</th>{horizons.map((h) => <th key={h} className="num">{h} d</th>)}</tr></thead>
                    <tbody>
                      {modelNodes.map((n) => (
                        <tr key={n}>
                          <td>{n}</td>
                          {horizons.map((h) => {
                            const s = m.drying[n].validation_counts[h]
                            return (
                              <td key={h} className="num">
                                {s ? <><b>{f1(s.model)}</b> / {f1(s.persistence)}<span className="muted small"> ({s.n})</span></> : '–'}
                              </td>
                            )
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <table style={{ marginTop: 14 }}>
                  <caption className="small muted" style={{ captionSide: 'bottom', textAlign: 'left', paddingTop: 6 }}>
                    Fitted parameters, raw counts. Plant stress starts at x_fc + p·(x_wp − x_fc).
                  </caption>
                  <thead><tr><th>Node</th><th className="num">x_fc</th><th className="num">x_wp</th><th className="num">p</th><th className="num">τ (d)</th><th className="num">k</th><th className="num">stress at</th></tr></thead>
                  <tbody>
                    {modelNodes.map((n) => {
                      const q = m.drying[n]
                      return <tr key={n}><td>{n}</td><td className="num">{fmtInt(q.raw_fc)}</td><td className="num">{fmtInt(q.raw_wp)}</td><td className="num">{q.p}</td><td className="num">{q.tau_d}</td><td className="num">{q.k}</td><td className="num">{fmtInt(q.stress_raw)}</td></tr>
                    })}
                  </tbody>
                </table>
              </Reveal>
              <Reveal className="card">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                  <h3 style={{ margin: 0 }}>Forecast vs reality</h3>
                  <span className="tag-exp">held-out days</span>
                </div>
                <p className="small" style={{ marginTop: 8 }}>
                  The model started from a single measurement ({d(snapshot.forecast_demo.dates[0], { day: 'numeric', month: 'long' })},
                  node {snapshot.forecast_demo.node}) and forecast the following days, none of which it saw while learning.
                  These values lie in the interpolated, unmeasured part of the water-content scale.
                </p>
                <ForecastChart demo={snapshot.forecast_demo} />
              </Reveal>
            </div>

            <Reveal className="card" style={{ marginTop: 20 }}>
              <h3>Wetting model, leave-one-event-out</h3>
              <div className="table-scroll">
                <table>
                  <caption className="small muted" style={{ captionSide: 'bottom', textAlign: 'left', paddingTop: 6 }}>
                    Error per rain event in raw sensor counts, each event predicted by a fit that never saw it. “Hit”
                    is how often “responded / didn’t” was called right.
                  </caption>
                  <thead><tr><th>Node</th><th className="num">Rain events</th><th className="num">Responded</th><th>Best variant</th><th className="num">Error, best</th><th className="num">Error, “no response”</th><th className="num">Hit, best</th></tr></thead>
                  <tbody>
                    {modelNodes.map((n) => {
                      const w = m.wetting[n]
                      return (
                        <tr key={n}>
                          <td>{n}</td><td className="num">{w.events}</td><td className="num">{w.responded}</td>
                          <td>{WETTING_LABEL[w.best]}{Object.keys(w.params).length ? <span className="muted small"> ({Object.entries(w.params).map(([k, v]) => `${k} ${v}`).join(', ')})</span> : null}</td>
                          <td className="num"><b>{f1(w.rmse_loo_counts[w.best])}</b></td><td className="num">{f1(w.rmse_loo_counts.none)}</td>
                          <td className="num">{Math.round(100 * w.hit_rate[w.best])} %</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
              <p className="small" style={{ margin: '10px 0 0' }}>
                Node 4 behaves like a textbook bucket: the top layer holds back the first few millimetres, then the
                reading drops within 1–2 hours. Node 5 responds in proportion to rain, but 11–50 hours later. Node 1
                barely follows the station’s rain at all and gets wetter on dry days, so water seems to reach that spot
                another way.
              </p>
            </Reveal>

            <div className="grid grid-2" style={{ marginTop: 20 }}>
              <Reveal className="card">
                <h3>On the dashboard</h3>
                <p style={{ margin: 0 }}>
                  Both models are ported line for line to JavaScript and run in the browser on Open-Meteo’s 16-day
                  forecast. One line assumes no rain; a second adds forecast rain through the wetting model. The card
                  shows the days left until <b>plant stress</b>, where Ks starts to fall: a model estimate, not yet checked
                  against the plants. Open-Meteo’s ET0 is scaled
                  by 0.72 to match the station’s, because the models were fitted on station weather.
                </p>
              </Reveal>
              <Reveal className="card">
                <h3>Limits, stated plainly</h3>
                <p>
                  The models running today were fitted on one summer ({d(m.fitted_from)} – {d(m.fitted_to)}) at one
                  site, with a handful of held-out forecasts per node. Winter (frozen soil, almost no evaporation) is
                  outside what they have seen, and where a node never dried far enough its wilting point is a guess.
                </p>
                <p style={{ margin: 0 }}>
                  A refit on data through November made them worse, not better, because the last weeks include the
                  nodes being taken out of the ground: a probe pulled into the air reads as very dry soil. The next fit
                  will end the record at the removal and add the autumn that came before it.
                </p>
              </Reveal>
            </div>

            <Reveal className="narrow" style={{ marginTop: 24 }}>
              <h3>Compared with other approaches</h3>
              <p>
                The split drying and wetting model is being tested against alternatives on the same nodes and
                forecast days: the single FAO-56 bucket, a gradient-boosted (LightGBM) forecaster and the soil-physics
                simulator HYDRUS-1D. That comparison is still running and some of its results are being redone, so no
                numbers from it are quoted here yet.
              </p>
            </Reveal>

            <Reveal className="narrow" style={{ marginTop: 24 }}>
              <h3>How it got here</h3>
              <p>
                The first model was a single FAO-56 bucket of root-zone water with nine parameters, driven by rain
                and evaporation from a global weather model. On unseen days it lost to “tomorrow is the same as today”
                on every node. There were four reasons. The global model badly misplaced local storms (1.3 mm
                forecast for a 24.7 mm storm). One model was learning rain and drying at once. Percentages clipped at
                0–100 % threw information away. And there were more parameters than the data could tell apart.
                Switching to local station weather, raw sensor values, separate drying and wetting models and fewer
                parameters fixed it.
              </p>
            </Reveal>
          </div>
        </section>

        {/* 7. History */}
        <section id="history">
          <div className="wrap">
            <DocHead n={7} title="Field log">
              <p>
                What happened since the nodes went into the ground, including what broke. The hardware failures so
                far were build-quality problems, not the radio, the firmware or the cloud.
              </p>
            </DocHead>
            <Reveal className="narrow">
              <div className="history-key" aria-hidden="true">
                {KINDS.map(([k, label]) => <span key={k} style={{ '--k': `var(--${{ field: 'soil', data: 'water', model: 'leaf', fault: 'warn', fix: 'water-2' }[k]})` }}>{label}</span>)}
              </div>
              <ol className="history">
                {HISTORY.map((h) => (
                  <li key={h.date + h.title} className={`k-${h.kind}`}>
                    <div className="when">{d(h.date, { day: 'numeric', month: 'long' })}</div>
                    <b>{h.title}</b>
                    <p>{h.text}</p>
                  </li>
                ))}
              </ol>
            </Reveal>
          </div>
        </section>

        {/* 8. Next */}
        <section id="next" className="alt">
          <div className="wrap">
            <DocHead n={8} title="What’s next" />
            <div className="grid grid-2" style={{ marginTop: 16 }}>
              <Reveal className="card">
                <h3>Sealed, checked enclosures</h3>
                <p style={{ margin: 0 }}>IP67 boxes with cable glands and a gasketed antenna feedthrough, plus a solder and assembly check before deployment. Those are the two things that took out nodes 2 and 3.</p>
              </Reveal>
              <Reveal className="card">
                <h3>A health channel in the firmware</h3>
                <p style={{ margin: 0 }}>Battery voltage, reset reason and sensor health in every message, so a draining battery or a failing clock shows up within days, not after the node goes silent.</p>
              </Reveal>
              <Reveal className="card">
                <h3>Better water-content calibration</h3>
                <p style={{ margin: 0 }}>The percentages are a provisional estimate from one bench run, starting from oven-dried soil. Next: repeat it, measure wetter soil, use soil from each spot and check the result on the field nodes.</p>
              </Reveal>
              <Reveal className="card">
                <h3>A second site</h3>
                <p style={{ margin: 0 }}>A pilot on another plot with different soil, to measure how much water soil-based watering really saves for young trees, and to give the model something to generalise across.</p>
              </Reveal>
            </div>
            <Reveal className="narrow" style={{ marginTop: 28 }}>
              <h3>Links</h3>
              <ul className="clean">
                <li><a href="/">Live dashboard</a></li>
                <li><a href="/blue/">Blue Challenge presentation (Slovak)</a></li>
                <li>Source code: <a href={SRC.repo} target="_blank" rel="noopener noreferrer">github.com/pravoslavzilka/DryAhead</a></li>
                <li>Evaporation method: <a href={SRC.fao} target="_blank" rel="noopener noreferrer">FAO-56, Crop evapotranspiration</a></li>
              </ul>
            </Reveal>
          </div>
        </section>
      </main>

      <footer>
        <div className="wrap two-col">
          <div>
            <h2 style={{ fontSize: '1.5rem' }}>Pravoslav Žilka</h2>
            <p>
              Mechanical engineering student at Brno University of Technology. I’m building DryAhead for our family
              land in central Slovakia, where every summer I watch drought take young trees and water from the wells.
            </p>
            <p>Contact: <a href="mailto:pravoslav.zilka@gmail.com">pravoslav.zilka@gmail.com</a></p>
            <p className="small muted">
              Deployment figures as of {dLong(AS_OF)}; charts and model results from a data snapshot of{' '}
              {dLong(snapshot.generated)}. The page works without a connection to the database.
            </p>
          </div>
          <div>
            <h3>Sources</h3>
            <ol>
              <li>SHMÚ via TASR: <a href={SRC.shmu}>teraz.sk</a></li>
              <li>Groundwater 2026: <a href={SRC.sme}>sme.sk</a></li>
              <li>Seedling losses since 1951: <a href={SRC.konopka}>los.sk (Konôpka, 2013)</a></li>
              <li>Drought 2022, Lesy SR: <a href={SRC.lesy}>lesy.sk</a></li>
              <li>Young trees and watering: <a href={SRC.bn}>bratislavskenoviny.sk</a></li>
              <li>Soil sensors, 10–16 %: <a href={SRC.ucanr}>ucanr.edu</a></li>
              <li>Low-cost sensors, 28.8 %: <a href={SRC.pmc}>PMC11902337</a></li>
              <li>Zaježová weather station: <a href={SRC.meteo}>meteotekov.sk</a></li>
              <li>FAO-56: <a href={SRC.fao}>fao.org</a></li>
              <li>Differential evolution: <a href={SRC.scipyDE}>SciPy</a></li>
            </ol>
          </div>
        </div>
      </footer>
      <BackToTop />
    </>
  )
}

// Field deployment facts for the about page. Counts (readings, slots, days,
// delivery per node) are generated into stats.json by
// ml/option_one/export_about_stats.py; the charts and model scores read
// snapshot.json (ml/option_one/export_presentation_snapshot.py --out ...).
// What stays here is what only the field log knows: node status and history.
import stats from './stats.json'

export { stats as STATS }
export const DEPLOYED = stats.deployed
export const AS_OF = stats.as_of

// Hand-written status per node, as of STATUS_AS_OF. tone: ok | warn | off
export const STATUS_AS_OF = '2026-12-08'
export const NODE_STATUS = {
  1: { tone: 'warn', status: 'Taken out in Nov for meadow work; being rebuilt' },
  2: { tone: 'warn', status: 'Rebuilt 11 Oct; taken out in Nov; being rebuilt' },
  3: { tone: 'off', status: 'Retired; its board now runs node 2' },
  4: { tone: 'warn', status: 'Taken out in Nov for meadow work; being rebuilt' },
  5: { tone: 'warn', status: 'Taken out in Nov for meadow work; being rebuilt' },
}

// kind: field | data | model | fault | fix
export const HISTORY = [
  { date: '2026-06-29', kind: 'field', title: 'Five nodes and a hub go into the ground',
    text: 'Installed at five points within 500 m near Zaježová (Pliešovce). All sensors shift on day one while they settle into the soil, so analysis starts on 1 July.' },
  { date: '2026-07-15', kind: 'data', title: 'The first big storm',
    text: '24.7 mm at the local station. The four nodes reacted completely differently, from almost nothing to fully saturated, the first sign that every spot on the land needs water differently.' },
  { date: '2026-07-24', kind: 'data', title: '24 days without rain',
    text: 'Until 16 August not a drop fell at the station, which gave the cleanest drying curves of the season.' },
  { date: '2026-07-28', kind: 'fault', title: 'Node 3’s clock starts failing',
    text: 'Its DS3231 real-time clock stopped answering around midday, most likely from heat, and from 6 August it was almost dead. The readings kept coming, but without a timestamp.' },
  { date: '2026-08-08', kind: 'fault', title: 'Node 2 goes silent',
    text: 'A bad solder joint from the build kept its ESP32 from entering deep sleep, so it drained the battery. The repair attempt later destroyed the board for good.' },
  { date: '2026-09-03', kind: 'model', title: 'First model loses to “stays the same”',
    text: 'A single FAO-56 soil-water bucket model with nine parameters and gridded weather couldn’t beat the simplest forecast on any node. Finding out why led to the current model.' },
  { date: '2026-09-10', kind: 'fault', title: 'Node 3 stops transmitting',
    text: 'Poor sealing of the antenna chamber let water droplets in, and the contamination cut the radio link. The board itself survived.' },
  { date: '2026-09-25', kind: 'model', title: 'The drying model works',
    text: 'Rebuilt around the local weather station, raw sensor values and separate drying and wetting models, it beats both baselines at 7 days ahead on nodes 1, 4 and 5.' },
  { date: '2026-09-27', kind: 'model', title: 'Drought forecast goes live',
    text: 'The dashboard now runs both models in the browser on a 16-day weather forecast and shows when each spot reaches plant stress if no rain falls.' },
  { date: '2026-10-05', kind: 'fault', title: 'Node 5’s battery runs out',
    text: 'Six days without data until the battery was swapped.' },
  { date: '2026-10-11', kind: 'fix', title: 'Recovery and rebuild',
    text: 'Node 3’s full flash log (10,075 readings) was read out over USB, and 505 readings the radio had missed were backfilled. Its board was then reprogrammed and fitted into node 2’s body, and the new node 2 started reporting the same evening. Node 5 got a new battery.' },
  { date: '2026-11-08', kind: 'field', title: 'Nodes come out for meadow work',
    text: 'In November the nodes were taken out of the meadows so the land could be worked: node 4 first (last reading 8 November), the others by 29 November. Readings from these weeks show the nodes being moved and handled, not the soil.' },
  { date: '2026-11-22', kind: 'data', title: 'Bench calibration with oven-dried soil',
    text: '800 ml of oven-dried soil wetted step by step to 26.5 % water by volume while three bench probes read it. The fitted curve replaces the straight air-to-water line, which overstated the water in the soil.' },
  { date: '2026-11-25', kind: 'fix', title: 'Dashboard switches to estimated water content',
    text: 'The dashboard and the public pages now show provisional water content from the bench curve, with drought status first; model errors are reported in raw sensor counts.' },
  { date: '2026-12-08', kind: 'model', title: 'Autumn refit held back',
    text: 'Refitting both models on data through November made them worse, because the record now ends with the removal. The dashboard keeps the summer fit; the next fit will cut the record where the removal started.' },
  { date: '2026-12-08', kind: 'fix', title: 'Rebuilding for the next season',
    text: 'All nodes are being rebuilt with the lessons of the first season before they go back into the ground.' },
]

// Proof, not part of the product: an object described by data becomes a part of the library.
//   node parts/recipe.mjs jet      reads parts/jet/recipe.jsonl, writes jet.glb and part.json
// The first line names the object. Every other line is one part, in metres, so a part can be built as soon as its line is complete.
// Nothing in a recipe is code: unknown shapes, materials and numbers out of range end the build with the name of the part.
import {readFileSync} from 'node:fs';
import {Assembly, T, tau, pi} from './make.mjs';

const MATERIALS = new Set('chrome steel iron dark brass gold copper enamel black white resin blue sky red orange yellow teal violet carbon mint'.split(' '));
const SCALE = 1000 / 30;                       // one metre becomes 33 mm of the model
const rad = degrees => degrees * pi / 180;

function num(v, low = -200, high = 200) {
  if (typeof v !== 'number' || !Number.isFinite(v) || v < low || v > high) throw Error('number ' + v);
  return v;
}
function list(v, least, most = 80) {
  if (!Array.isArray(v) || v.length < least || v.length > most) throw Error('list');
  return v;
}
function mesh(points, index) {
  const g = new T.BufferGeometry();
  g.setAttribute('position', new T.Float32BufferAttribute(points, 3));
  g.setIndex(index);
  g.computeVertexNormals();
  return g;
}

// Ellipses [z, radius x, radius y, centre y, centre x] joined along z. `arc` and `z` take a patch of the same skin, such as a window.
function skin(rings, {n = 48, arc = [0, 360], lift = 0, z}) {
  let rows = list(rings, 2).map(r => r.map(v => num(v)));
  if (z) {
    const at = q => {
      const i = Math.max(1, rows.findIndex(r => r[0] >= q)), a = rows[i - 1], b = rows[i], t = (q - a[0]) / (b[0] - a[0]);
      return [0, 1, 2, 3, 4].map(k => (a[k] ?? 0) + ((b[k] ?? 0) - (a[k] ?? 0)) * t);
    };
    const steps = Math.max(2, Math.ceil((z[1] - z[0]) / .25));
    rows = Array.from({length: steps + 1}, (_, i) => at(z[0] + (z[1] - z[0]) * i / steps));
  }
  const whole = arc[1] - arc[0] >= 360, m = whole ? n : Math.max(3, Math.round(n * (arc[1] - arc[0]) / 360));
  const points = [], index = [];
  for (const [q, rx, ry, cy = 0, cx = 0] of rows) for (let j = 0; j <= m; j++) {
    const a = rad(arc[0] + (arc[1] - arc[0]) * j / m);
    points.push(cx + (rx + lift) * Math.cos(a), cy + (ry + lift) * Math.sin(a), q);
  }
  for (let i = 0; i < rows.length - 1; i++) for (let j = 0; j < m; j++) {
    const k = i * (m + 1) + j;
    index.push(k, k + 1, k + m + 1, k + 1, k + m + 2, k + m + 1);
  }
  if (whole) for (const end of [0, rows.length - 1]) {
    const c = points.length / 3, [q, , , cy = 0, cx = 0] = rows[end];
    points.push(cx, cy, q);
    for (let j = 0; j < m; j++) { const k = end * (m + 1) + j; index.push(c, ...(end ? [k, k + 1] : [k + 1, k])); }
  }
  return mesh(points, index);
}

// Aerofoils [x, y, z of the nose, chord, thickness, twist] joined along the span. `up` stands them upright, like a fin.
function foil(sections, {up = false, n = 16} = {}) {
  const points = [], index = [], m = 2 * n, rows = list(sections, 2, 12);
  const half = (t, x) => 5 * t * (.2969 * Math.sqrt(x) - .126 * x - .3516 * x ** 2 + .2843 * x ** 3 - .1036 * x ** 4);
  for (const row of rows) {
    const [x, y, z, chord, thick, twist = 0] = row.map(v => num(v)), a = rad(twist);
    for (let i = 0; i < m; i++) {
      const u = (1 - Math.cos(pi * (i <= n ? i : m - i) / n)) / 2, back = -u * chord;
      const high = (i <= n ? 1 : -1) * half(thick, u) * chord + (up ? 0 : .018 * chord * Math.sin(pi * u));
      const p = high * Math.cos(a) - back * Math.sin(a), q = high * Math.sin(a) + back * Math.cos(a);
      points.push(up ? x + p : x, up ? y : y + p, z + q);
    }
  }
  for (let s = 0; s < rows.length - 1; s++) for (let i = 0; i < m; i++) {
    const a = s * m + i, b = s * m + (i + 1) % m;
    index.push(a, a + m, b, b, a + m, b + m);
  }
  for (const s of [0, rows.length - 1]) for (let i = 1; i < m - 1; i++) {
    const k = s * m;
    index.push(k, ...(s ? [k + i + 1, k + i] : [k + i, k + i + 1]));
  }
  return mesh(points, index);
}

function blades({n, r: [inner, outer], chord: [c0, c1], twist: [t0, t1]}) {
  const one = foil([[inner, 0, c0 / 2, c0, .07, t0], [(inner + outer) / 2, 0, (c0 + c1) / 4, (c0 + c1) / 2, .06, (t0 + t1) / 2],
    [outer, 0, c1 / 2, c1, .05, t1]], {n: 5}).toNonIndexed(), points = [];
  for (let i = 0; i < num(n, 2, 60); i++) points.push(...one.clone().rotateZ(i * tau / n).attributes.position.array);
  return mesh(points, points.flatMap((_, i) => i % 3 ? [] : [i / 3]));
}

const SHAPES = {
  skin: (s, known) => {
    const rings = typeof s.skin === 'string' ? known[s.skin] : s.skin;
    if (s.name) known[s.name] = rings;
    return skin(rings, s);
  },
  foil: s => foil(s.foil, s),
  blades: s => blades(s.blades),
  lathe: s => new T.LatheGeometry(list(s.lathe, 2).map(([r, z]) => new T.Vector2(num(r, 0), num(z))), 40).rotateX(pi / 2),
  box: s => new T.BoxGeometry(...list(s.box, 3, 3).map(v => num(v, .005))),
  ball: s => new T.SphereGeometry(num(s.ball, .01), 24, 16),
  tube: s => new T.TubeGeometry(new T.CatmullRomCurve3(list(s.tube, 2).map(p => new T.Vector3(...p.map(v => num(v))))), 20, num(s.r, .005), 10)
};

function turnOver(g) {                          // every triangle the other way round
  const index = g.index, points = g.attributes.position.array;
  if (index) for (let i = 0; i < index.count; i += 3) { const k = index.getX(i); index.setX(i, index.getX(i + 1)); index.setX(i + 1, k); }
  else for (let i = 0; i < points.length; i += 9) for (let k = 0; k < 3; k++) [points[i + k], points[i + 3 + k]] = [points[i + 3 + k], points[i + k]];
  g.deleteAttribute('normal');
  g.computeVertexNormals();
  return g;
}
const mirror = g => turnOver(g.scale(-1, 1, 1));
function volume(g) {                            // negative when a closed shape is inside out
  const p = g.attributes.position, at = i => new T.Vector3().fromBufferAttribute(p, g.index ? g.index.getX(i) : i);
  let sum = 0;
  for (let i = 0; i < (g.index ?? p).count; i += 3) sum += at(i).dot(at(i + 1).cross(at(i + 2))) / 6;
  return sum;
}

function shapesOf(line, known) {
  const out = [];
  for (const s of list(line.make, 1, 24)) {
    const kind = Object.keys(SHAPES).find(k => k in s);
    if (!kind || !MATERIALS.has(s.mat)) throw Error('shape or material');
    let shape = SHAPES[kind](s, known);
    if (!s.arc && volume(shape) < 0) shape = turnOver(shape);
    if (s.turn) { const [x, y, z] = s.turn.map(rad); shape.rotateX(x).rotateY(y).rotateZ(z); }
    const row = s.row || {n: 1, from: s.at || [0, 0, 0], to: s.at || [0, 0, 0]};
    for (let i = 0; i < num(row.n, 1, 200); i++) {
      const spot = row.from.map((v, k) => num(v) + (num(row.to[k]) - v) * (row.n > 1 ? i / (row.n - 1) : 0));
      const placed = shape.clone().translate(...spot);
      out.push([s.mat, placed], ...(s.both ? [[s.mat, mirror(placed.clone())]] : []));
    }
  }
  return out;
}

export async function build(text, file) {
  const [head, ...lines] = text.trim().split('\n').map(line => JSON.parse(line)), known = {};
  if (lines.length < 3 || lines.length > 60) throw Error('3 to 60 parts');
  const {ar, aliases, views, section = [], headline, detail, demo} = head, big = v => v.map(x => x * SCALE);
  const a = new Assembly(file, {ar, aliases, views, section, headline, detail, ...(demo && {demo}), projection: big(head.projection),
    labels: (head.labels || []).map(l => ({...l, anchor: big(l.anchor)})), facts: [], source: 'recipe.jsonl',
    drawing: 'Built from a recipe: a teaching shape, not a real product.'});
  for (const line of lines) try {
    const made = shapesOf(line, known), pivot = line.pivot && big(line.pivot);
    const sides = [[line.part, line.ar, 1], ...(line.twin ? [[line.twin.part, line.twin.ar, -1]] : [])];
    for (const [id, name, side] of sides) {
      const [x, y, z] = big(line.away);
      const body = a.part(id, name, line.note, line.stuff || '', [x * side, y, z], {density: line.see ?? .2,
        ...(pivot && {pivot: [pivot[0] * side, pivot[1], pivot[2]]}), ...(line.ratio && {ratio: line.ratio})});
      for (const [mat, shape] of made) body.add(mat, (side < 0 ? mirror(shape.clone()) : shape.clone()).scale(SCALE, SCALE, SCALE));
    }
  } catch (problem) { throw Error(`${line.part}: ${problem.message}`); }
  await a.save();
}

if (process.argv[2]) {
  const file = new URL(`./${process.argv[2].replace(/[^a-z0-9_]/g, '')}/recipe.jsonl`, import.meta.url), start = performance.now();
  await build(readFileSync(file, 'utf8'), file);
  console.log(Math.round(performance.now() - start), 'ms');
}

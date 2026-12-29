// ngspice inside JavaScript (npm i eecircuit-engine@1.9.0): the homework circuit, a charging capacitor, and a ladder of 600 parts
import { performance } from 'node:perf_hooks';
const t0 = performance.now(); const { Simulation } = await import('eecircuit-engine'); const t1 = performance.now();
const sim = new Simulation(); await sim.start(); const t2 = performance.now();
const run = async net => { sim.setNetList(net); const a = performance.now(); const r = await sim.runSim(); return [r, performance.now() - a]; };
const last = (r, n) => { const d = r.data.find(x => x.name.toLowerCase() === n); return d && d.values.at(-1); };
const [a, ta] = await run(`problem 3.7
Vs S 0 12
R1 S A 1k
R2 A 0 4k
R3 A B 2k
R4 B 0 2k
.tran 1m 2m
.end`);
console.log('dc', 'VA', last(a, 'v(a)'), 'VB', last(a, 'v(b)'), ta.toFixed(0) + ' ms');
const [b, tb] = await run(`rc
Vs in 0 PULSE(0 5 0 1n 1n 10 20)
R1 in c 10k
C1 c 0 100u IC=0
.tran 10m 5 0 10m UIC
.end`);
const t = b.data.find(x => x.type === 'time' || x.name === 'time').values, v = b.data.find(x => x.name.toLowerCase() === 'v(c)').values; const at = q => { let i = t.findIndex(x => x >= q); return v[i]; };
console.log('rc', [1, 2, 5].map(q => [q, at(q).toFixed(3), (5 * (1 - Math.exp(-q))).toFixed(3)].join(' ')).join(' | '), t.length + ' points', tb.toFixed(0) + ' ms');
let big = 'ladder\nV1 n0 0 SIN(0 1 1k)\n'; for (let i = 0; i < 300; i++) big += `R${i} n${i} n${i + 1} 100\nC${i} n${i + 1} 0 1n\n`; big += '.tran 5u 2m\n.end'; const [c, tc] = await run(big); console.log('600 parts', c.numPoints, 'points', tc.toFixed(0) + ' ms'); console.log('load', (t1 - t0).toFixed(0), 'start', (t2 - t1).toFixed(0)); process.exit(0);

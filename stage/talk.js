// Ears, voice and the bridge to Claude. Everything here may be missing in a given window; the page works without it.
import { log, Turn } from './core.js';
const use = name => globalThis.claude?.use ? Promise.race([claude.use(name).catch(() => null), new Promise(ok => setTimeout(() => ok(null), 65000))]) : Promise.resolve(null);
export const have = { sample: null, tts: null, dictation: null, desktop: null };
export const ready = Object.fromEntries(['sample', 'tts', 'dictation', 'desktop'].map(k => [k, use(k).then(v => (have[k] = v, v))]));

// ---- plain Arabic for matching ----
export const norm = s => s.toLowerCase().replace(/[\u064b-\u0652\u0640]/g, '').replace(/[أإآٱ]/g, 'ا').replace(/ة/g, 'ه').replace(/ى/g, 'ي').replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d)).replace(/(\d)[٫,](?=\d)/g, '$1.').replace(/[؟?!,،:؛"'«»()]/g, ' ').replace(/\s+/g, ' ').trim();
const N = { صفر: 0, واحد: 1, وحده: 1, واحده: 1, اثنين: 2, ثنين: 2, ثنتين: 2, ثلاثه: 3, ثلاث: 3, اربعه: 4, اربع: 4, خمسه: 5, خمس: 5, سته: 6, ست: 6, سبعه: 7, سبع: 7, ثمانيه: 8, ثمان: 8, تسعه: 9, تسع: 9, عشره: 10, عشر: 10, احدعش: 11, حدعش: 11, اثنعش: 12, ثنعش: 12, اطنعش: 12, ثلطعش: 13, اربعطعش: 14, خمسطعش: 15, ستطعش: 16, سبعطعش: 17, ثمنطعش: 18, تسعطعش: 19, عشرين: 20, ثلاثين: 30, اربعين: 40, خمسين: 50, ستين: 60, سبعين: 70, ثمانين: 80, تسعين: 90, ميه: 100, مئه: 100, ميتين: 200, مئتين: 200, ثلاثميه: 300, اربعميه: 400, خمسميه: 500, ستميه: 600, سبعميه: 700, ثمنميه: 800, ثمانميه: 800, تسعميه: 900 }, PART = { ونص: 0.5, ونصف: 0.5, وربع: 0.25 };
export function number(t) { // "2.5 كيلو", "كيلوين ونص", "نص كيلو", "خمسه وعشرين", "اربعه فاصله سبعه كيلو", "ثلاثه الاف"
  const w = t.replace(/\b[rx]\d+\b/g, ' ').replace(/(\d)\s*(k|ك)(?= |$)/g, '$1 كيلو').split(' ').filter(Boolean), val = x => /^\d+(\.\d+)?$/.test(x) ? +x : x in N ? N[x] : null, i = w.findIndex(x => val(x) !== null), kilo = w.findIndex(x => /^كيلو(ين)?$/.test(x));
  if (i < 0) { if (kilo < 0) return null; return { v: (w[kilo] === 'كيلوين' ? 2 : /^نصف?$/.test(w[kilo - 1]) ? 0.5 : 1) + (PART[w[kilo + 1]] || 0), k: true }; }
  let v = val(w[i]), j = i + 1; for (; j < w.length; j++) { const x = w[j], and = x[0] === 'و' && !(x in N) ? val(x.slice(1)) : null; if (and !== null) v += and; else if (val(x) === 100 && v < 10) v *= 100; else if (/^(الف|الاف)$/.test(x)) v *= 1000; else if (x === 'فاصله' && val(w[j + 1] || '') !== null) v = +`${v}.${val(w[++j])}`; else if (x in PART) v += PART[x]; else break; }
  const k = /^كيلو$/.test(w[j] || ''); return { v: v + (k ? PART[w[j + 1]] || 0 : 0), k };
}

// ---- voice out ----
export const voice = {
  on: false, busy: false,
  async kind() { if (have.tts) return 'claude'; return 'speechSynthesis' in window && speechSynthesis.getVoices().some(v => /^ar/i.test(v.lang)) ? 'device' : null; },
  async speak(text) {
    const k = await this.kind(); if (!k) return false; this.busy = true;
    try { if (k === 'claude') { await have.tts.speak(text, { language: 'ar', rate: 1.05 }); return true; } return await new Promise(ok => { const u = new SpeechSynthesisUtterance(text), v = speechSynthesis.getVoices().filter(v => /^ar/i.test(v.lang)); u.voice = v.find(q => /SA/i.test(q.lang)) || v[0]; u.lang = u.voice.lang; u.rate = 1.05; u.onend = () => ok(true); u.onerror = () => ok(false); speechSynthesis.speak(u); }); } catch { return false; } finally { this.busy = false; }
  },
  stop() { this.busy = false; try { have.tts?.stop?.(); } catch { } try { speechSynthesis?.cancel(); } catch { } },
};
if ('speechSynthesis' in window) speechSynthesis.getVoices();

// ---- voice in: hold to talk ----
export const ears = {
  live: false, text: '', final: '',
  bind(show) { const d = have.dictation; if (!d || this.bound) return; this.bound = true; d.onPartial(({ text }) => { this.text = this.final + text; show(this.text); }); d.onFinal(({ text }) => { this.final += text + ' '; this.text = this.final; show(this.text); }); d.onState(({ state }) => { this.live = state !== 'idle'; }); },
  start(show) { const d = have.dictation; if (!d) return Promise.resolve(false); this.bind(show); this.text = this.final = ''; return d.start().then(() => true, e => { if (e?.code === 'not_granted') have.dictation = null; return false; }); },
  async stop() { try { await have.dictation?.stop(); } catch { } return this.text.trim(); },
};

// ---- the brain, when a phrase is not one of the known ones ----
let asking = null;
export async function think(text, scene, pointing) {
  const sample = have.sample; if (!sample) return null; asking?.abort(); asking = new AbortController(); const t0 = performance.now(), d = scene.describe();
  const ask = `You are Mut'his (مطحس), a Saudi voice companion. A visual scene is open over the user's screen and he just spoke to you.
Answer in natural Saudi dialect: one or two short sentences, at most 30 words, digits for numbers, no lists or symbols.
You act only by setting the scene's state; the stage animates the change by itself. Do not predict numbers that result from a change: the scene computes and says them.
Reply with JSON only: {"say": string, "set": object or null, "open": "circuit" | "rc" | "engine" | "gears" | "cpu" | "search" | null, "undo": boolean}
"set" may contain only these keys: ${d.keys}
If the scene cannot do what he wants, say so in one sentence and set null. Use only the facts below for numbers.
SCENE: ${d.about}
STATE NOW: ${JSON.stringify(scene.store.s)}
FACTS: ${d.facts}
HE IS POINTING AT: ${pointing || 'nothing'}
HE SAID: ${text}`;
  try { const out = await sample.json(ask, { modelTier: 'default', signal: asking.signal }); const ms = Math.round(performance.now() - t0); log('in', 'brain', { by: 'claude', ms, out }); return { ...out, ms }; } catch (e) { log('in', 'brain', { by: 'claude', error: e?.code || 'failed' }); return { error: e?.code || 'failed' }; }
}
export const hush = () => { asking?.abort(); asking = null; voice.stop(); };

import type { Contact } from '@/lib/match';

/** The game's sounds, made by the browser (no files): the whistle, the ball, the crowd. */

const KEY = 'game-muted';
const VOLUME = 0.6;

let context: AudioContext | null = null;
let out: GainNode | null = null;
let noise: AudioBuffer | null = null;
let claps: AudioBuffer | null = null;

export function isMuted(): boolean {
  try {
    return localStorage.getItem(KEY) === '1';
  } catch {
    return false;
  }
}

export function setMuted(muted: boolean) {
  try {
    localStorage.setItem(KEY, muted ? '1' : '0');
  } catch {
    // Not kept: the next visit starts with the sound on.
  }
  if (context && out) {
    out.gain.setTargetAtTime(muted ? 0 : VOLUME, context.currentTime, 0.02);
  }
}

/** Readies the sounds: to call from a tap, browsers keep them silent before one. */
export function readySounds() {
  if (typeof AudioContext === 'undefined') {
    return;
  }
  if (!context) {
    context = new AudioContext();
    out = new GainNode(context, { gain: isMuted() ? 0 : VOLUME });
    out.connect(new DynamicsCompressorNode(context)).connect(context.destination);
    noise = context.createBuffer(1, context.sampleRate, context.sampleRate);
    const samples = noise.getChannelData(0);
    samples.forEach((_, i) => (samples[i] = Math.random() * 2 - 1));
    claps = applauseOf(context);
  }
  void context.resume().catch(() => {});
}

/** Silence, what was playing cut. */
export function stopSounds() {
  void context?.close().catch(() => {});
  context = out = noise = claps = null;
}

const APPLAUSE_S = 3;
const CLAPS = 420;

/** A crowd's applause: hundreds of short claps, many at first, then fewer. */
function applauseOf(audio: AudioContext): AudioBuffer {
  const rate = audio.sampleRate;
  const buffer = audio.createBuffer(1, APPLAUSE_S * rate, rate);
  const samples = buffer.getChannelData(0);
  for (let n = 0; n < CLAPS; n++) {
    const at = Math.floor(Math.random() ** 1.6 * (APPLAUSE_S - 0.1) * rate);
    const loud = 0.15 + 0.35 * Math.random();
    const fade = (0.003 + 0.005 * Math.random()) * rate;
    // Each hand its own tone: smoothed noise.
    const soft = 0.2 + 0.5 * Math.random();
    let last = 0;
    for (let i = 0; i < fade * 6; i++) {
      last += soft * (Math.random() * 2 - 1 - last);
      samples[at + i] += loud * last * Math.exp(-i / fade);
    }
  }
  return buffer;
}

/** A gain rising to `peak` then dying away over `seconds`, into `to`. */
function swell(audio: AudioContext, to: AudioNode, at: number, peak: number, rise: number, seconds: number): GainNode {
  const gain = new GainNode(audio, { gain: 0 });
  gain.gain.setValueAtTime(0.0001, at);
  gain.gain.exponentialRampToValueAtTime(peak, at + rise);
  gain.gain.exponentialRampToValueAtTime(0.0001, at + seconds);
  gain.connect(to);
  return gain;
}

// Each touch's loudness and brightness; a serve and an attack crack, a set is barely heard.
const HITS: Partial<Record<Contact['type'], { loud: number; bright: number; low: number }>> = {
  serve: { loud: 0.8, bright: 2200, low: 190 },
  attack: { loud: 1, bright: 2600, low: 200 },
  block: { loud: 0.7, bright: 1800, low: 170 },
  pass: { loud: 0.5, bright: 1100, low: 160 },
  dig: { loud: 0.6, bright: 1200, low: 160 },
  set: { loud: 0.25, bright: 1400, low: 220 },
  floor: { loud: 0.9, bright: 700, low: 110 },
};

/** The ball touched, lower and longer as the play is slow. */
export function hitSound(type: Contact['type'], speed = 1) {
  const hit = HITS[type];
  if (!context || !out || !noise || !hit) {
    return;
  }
  const slow = Math.max(0.45, Math.min(1, speed));
  const at = context.currentTime;
  const slap = new AudioBufferSourceNode(context, { buffer: noise, playbackRate: slow });
  slap.connect(new BiquadFilterNode(context, { type: 'lowpass', frequency: hit.bright * slow })).connect(swell(context, out, at, hit.loud * 0.6, 0.002, 0.07 / slow));
  slap.start(at, Math.random() * 0.5, 0.2);
  const thump = new OscillatorNode(context, { frequency: hit.low * slow });
  thump.frequency.exponentialRampToValueAtTime(hit.low * slow * 0.45, at + 0.12 / slow);
  thump.connect(swell(context, out, at, hit.loud * 0.7, 0.003, 0.16 / slow));
  thump.start(at);
  thump.stop(at + 0.2 / slow);
}

/** The referee's whistle, `seconds` long: two close tones shaken by the pea. */
export function whistle(seconds = 0.35) {
  if (!context || !out) {
    return;
  }
  const at = context.currentTime;
  const end = at + seconds;
  const level = new GainNode(context, { gain: 0 });
  level.gain.setValueAtTime(0, at);
  level.gain.linearRampToValueAtTime(0.16, at + 0.02);
  level.gain.setValueAtTime(0.16, end - 0.04);
  level.gain.linearRampToValueAtTime(0, end);
  level.connect(out);
  const shaken = new GainNode(context, { gain: 0.6 });
  shaken.connect(level);
  const pea = new OscillatorNode(context, { frequency: 38 });
  pea.connect(new GainNode(context, { gain: 0.4 })).connect(shaken.gain);
  const tones = [2750, 2960].map((frequency) => new OscillatorNode(context as AudioContext, { frequency, type: 'triangle' }));
  tones.forEach((tone) => tone.connect(shaken));
  [pea, ...tones].forEach((node) => {
    node.start(at);
    node.stop(end);
  });
}

/** The crowd applauding and cheering, louder for a match. */
export function cheer(loud = 0.6) {
  if (!context || !out || !noise || !claps) {
    return;
  }
  const at = context.currentTime;
  const hands = new AudioBufferSourceNode(context, { buffer: claps });
  hands.connect(swell(context, out, at, loud, 0.15, APPLAUSE_S));
  hands.start(at);
  // Voices: noise through a mouth's two resonances.
  const voices = new AudioBufferSourceNode(context, { buffer: noise, loop: true });
  const roar = swell(context, out, at, loud * 0.35, 0.35, 1.8);
  for (const frequency of [750, 1250]) {
    voices.connect(new BiquadFilterNode(context, { type: 'bandpass', frequency, Q: 4 })).connect(roar);
  }
  voices.start(at);
  voices.stop(at + 2);
}

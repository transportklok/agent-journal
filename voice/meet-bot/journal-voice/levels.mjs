// Loudness of a 16-bit PCM WAV, window by window, in dBFS; silence is the floor of -120.

export const FLOOR_DB = -120;

/** The loudness of each window of the WAV: { seconds, until, db }[], in seconds from the start of the recording. */
export function wavLevels(buffer, windowSeconds = 0.5) {
  const format = chunk(buffer, 'fmt ');
  const data = chunk(buffer, 'data');
  const channels = buffer.readUInt16LE(format.start + 2);
  const rate = buffer.readUInt32LE(format.start + 4);
  const bits = buffer.readUInt16LE(format.start + 14);
  if (bits !== 16) throw new Error(`only 16-bit PCM is read, this WAV has ${bits} bits`);
  const frame = channels * 2;
  const frames = Math.floor(data.size / frame);
  const perWindow = Math.max(1, Math.round(rate * windowSeconds));
  const levels = [];
  for (let first = 0; first < frames; first += perWindow) {
    const last = Math.min(frames, first + perWindow);
    let sum = 0;
    for (let f = first; f < last; f++) {
      for (let c = 0; c < channels; c++) {
        const sample = buffer.readInt16LE(data.start + f * frame + c * 2) / 32768;
        sum += sample * sample;
      }
    }
    const rms = Math.sqrt(sum / ((last - first) * channels));
    levels.push({ seconds: first / rate, until: last / rate, db: rms > 0 ? Math.max(FLOOR_DB, 20 * Math.log10(rms)) : FLOOR_DB });
  }
  return levels;
}

/** The loudest level of the windows that overlap [from, to) seconds, or the floor when none does. */
export function loudestBetween(levels, from, to) {
  return levels
    .filter((level) => level.seconds < to && level.until > from)
    .reduce((loudest, level) => Math.max(loudest, level.db), FLOOR_DB);
}

/** Seconds of the recording louder than the threshold. */
export function secondsAbove(levels, thresholdDb) {
  return levels.filter((level) => level.db > thresholdDb).reduce((sum, level) => sum + level.until - level.seconds, 0);
}

/** Whether `pactl list short source-outputs` lists at least `count` recorders. */
export function recordersListed(listing, count) {
  return listing.split('\n').filter((line) => line.trim() !== '').length >= count;
}

/** A mono 16-bit PCM WAV holding a sine tone, for the self-test. */
export function toneWav(seconds = 1, hertz = 440, rate = 48000, amplitude = 0.5) {
  const frames = Math.round(seconds * rate);
  const buffer = Buffer.alloc(44 + frames * 2);
  buffer.write('RIFF', 0);
  buffer.writeUInt32LE(36 + frames * 2, 4);
  buffer.write('WAVE', 8);
  buffer.write('fmt ', 12);
  buffer.writeUInt32LE(16, 16);
  buffer.writeUInt16LE(1, 20);
  buffer.writeUInt16LE(1, 22);
  buffer.writeUInt32LE(rate, 24);
  buffer.writeUInt32LE(rate * 2, 28);
  buffer.writeUInt16LE(2, 32);
  buffer.writeUInt16LE(16, 34);
  buffer.write('data', 36);
  buffer.writeUInt32LE(frames * 2, 40);
  for (let f = 0; f < frames; f++) {
    buffer.writeInt16LE(Math.round(Math.sin((2 * Math.PI * hertz * f) / rate) * amplitude * 32767), 44 + f * 2);
  }
  return buffer;
}

/** The value at the fraction p of the sorted samples, nearest rank; NaN for none. */
export function percentile(values, p) {
  if (values.length === 0) return Number.NaN;
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.min(sorted.length - 1, Math.ceil(p * sorted.length) - 1)];
}

/** A mono 16-bit PCM WAV of silence, played ahead of speech so a cold sink swallows the silence and not the first words. */
export function silenceWav(seconds = 1, rate = 48000) {
  return toneWav(seconds, 440, rate, 0);
}

/** Where a RIFF chunk's body starts and how long it is; a size past the end (a recording cut off) is read to the end. */
function chunk(buffer, id) {
  let at = 12;
  while (at + 8 <= buffer.length) {
    const size = buffer.readUInt32LE(at + 4);
    if (buffer.toString('ascii', at, at + 4) === id) {
      return { start: at + 8, size: Math.min(size, buffer.length - at - 8) };
    }
    at += 8 + size + (size % 2);
  }
  throw new Error(`the WAV has no ${id.trim()} chunk`);
}

// Proves the audio graph without a meeting: what the bot says reaches only its microphone (voice_mic), and what the
// meeting plays (meet_in) reaches only what the bot records (meet_in.monitor), so the bot never hears its own voice.
import fs from 'node:fs/promises';
import { execFile, spawn } from 'node:child_process';
import { promisify } from 'node:util';
import { toneWav, wavLevels, recordersListed, FLOOR_DB } from './levels.mjs';

const run = promisify(execFile);
const out = process.env.OUT_DIR ?? '/out';
const HEARD_DB = -30;
const SILENT_DB = -70;

/** Waits until PulseAudio lists every recorder, so the tone never plays before a cold recorder is connected. */
async function recordersRunning(count) {
  for (let attempt = 0; attempt < 100; attempt++) {
    const { stdout } = await run('pactl', ['list', 'short', 'source-outputs']);
    if (recordersListed(stdout, count)) {
      await new Promise((resolve) => setTimeout(resolve, 300));
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  throw new Error(`${count} recorders never connected to PulseAudio`);
}

/** The loudest level each source records while the tone plays twice into the sink, the first play warming a cold sink. */
async function playInto(sink, sources) {
  const recorders = sources.map((source) => {
    const file = `${out}/selftest-${sink}-${source}.wav`;
    return { source, file, process: spawn('parecord', [`--device=${source}`, '--file-format=wav', file]) };
  });
  await recordersRunning(sources.length);
  for (let play = 0; play < 2; play++) {
    await run('paplay', [`--device=${sink}`, `${out}/selftest-tone.wav`]);
    await new Promise((resolve) => setTimeout(resolve, 300));
  }
  await new Promise((resolve) => setTimeout(resolve, 500));
  const graph = await run('pactl', ['list', 'short', 'sources']);
  const outputs = await run('pactl', ['list', 'short', 'source-outputs']);
  await fs.writeFile(`${out}/selftest-${sink}-graph.txt`, `${graph.stdout}\n${outputs.stdout}`);
  const loudest = {};
  for (const recorder of recorders) {
    recorder.process.kill('SIGINT');
    await new Promise((resolve) => recorder.process.once('exit', resolve));
    const levels = wavLevels(await fs.readFile(recorder.file));
    loudest[recorder.source] = Math.max(FLOOR_DB, ...levels.map((level) => level.db));
  }
  return loudest;
}

await fs.mkdir(out, { recursive: true });
await fs.writeFile(`${out}/selftest-tone.wav`, toneWav());
const spoken = await playInto('voice_out', ['voice_mic', 'meet_in.monitor', 'voice_out.monitor']);
const meeting = await playInto('meet_in', ['meet_in.monitor', 'voice_mic']);
const checks = {
  bot_voice_reaches_its_microphone: spoken.voice_mic > HEARD_DB,
  bot_voice_stays_out_of_what_it_hears: spoken['meet_in.monitor'] < SILENT_DB,
  meeting_reaches_what_the_bot_hears: meeting['meet_in.monitor'] > HEARD_DB,
  meeting_stays_out_of_the_bot_microphone: meeting.voice_mic < SILENT_DB,
};
const report = { spoken_into_voice_out: spoken, played_into_meet_in: meeting, checks };
await fs.writeFile(`${out}/selftest.json`, `${JSON.stringify(report, null, 2)}\n`);
console.log(JSON.stringify(report));
process.exit(Object.values(checks).every(Boolean) ? 0 : 1);

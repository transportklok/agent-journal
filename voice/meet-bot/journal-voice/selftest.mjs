// Proves the audio graph without a meeting: what the bot says reaches only its microphone (voice_mic), and what the
// meeting plays (meet_in) reaches only what the bot records (meet_in.monitor), so the bot never hears its own voice. It
// also launches Chrome as upstream's MeetBot does and proves a page's AudioContext, started without a click as Meet's
// is, plays into what the bot records.
import fs from 'node:fs/promises';
import { execFile, spawn } from 'node:child_process';
import { promisify } from 'node:util';
import { toneWav, wavLevels, recordersListed, FLOOR_DB } from './levels.mjs';
import { MeetBot } from '../src/bot/MeetBot.ts';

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

/** Plays the tone twice into the sink, the first play warming a cold sink. */
async function toneInto(sink) {
  for (let play = 0; play < 2; play++) {
    await run('paplay', [`--device=${sink}`, `${out}/selftest-tone.wav`]);
    await new Promise((resolve) => setTimeout(resolve, 300));
  }
}

/** The state of the Chrome page's AudioContext half a second after it started. */
let chromeAudioState = 'never read';

/** Plays a tone from an AudioContext a page starts on load, with no click, in Chrome launched as MeetBot launches it. */
async function toneFromChrome() {
  const bot = new MeetBot({ id: 'selftest-chrome', displayName: 'selftest', meetingUrl: 'http://localhost/', status: 'created' });
  const context = await bot['launchChromePersistentContext']();
  try {
    const page = context.pages()[0] ?? (await context.newPage());
    await page.route('http://localhost/**', (route) => route.fulfill({
      contentType: 'text/html',
      body: `<script>
        const ctx = new AudioContext();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        gain.gain.value = 0.5;
        osc.connect(gain).connect(ctx.destination);
        osc.start();
        osc.stop(ctx.currentTime + 2);
        setTimeout(() => { window.audioState = ctx.state; }, 500);
      </script>`,
    }));
    await page.goto('http://localhost/');
    await new Promise((resolve) => setTimeout(resolve, 2500));
    chromeAudioState = await page.evaluate(() => window.audioState);
  } finally {
    await context.close();
  }
}

/** The loudest level each source records while the play function sounds; files are named after the label. */
async function playInto(label, sources, play) {
  const recorders = sources.map((source) => {
    const file = `${out}/selftest-${label}-${source}.wav`;
    return { source, file, process: spawn('parecord', [`--device=${source}`, '--file-format=wav', file]) };
  });
  await recordersRunning(sources.length);
  await play();
  await new Promise((resolve) => setTimeout(resolve, 500));
  const graph = await run('pactl', ['list', 'short', 'sources']);
  const outputs = await run('pactl', ['list', 'short', 'source-outputs']);
  await fs.writeFile(`${out}/selftest-${label}-graph.txt`, `${graph.stdout}\n${outputs.stdout}`);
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
const spoken = await playInto('voice_out', ['voice_mic', 'meet_in.monitor', 'voice_out.monitor'], () => toneInto('voice_out'));
const meeting = await playInto('meet_in', ['meet_in.monitor', 'voice_mic'], () => toneInto('meet_in'));
const chrome = await playInto('chrome', ['meet_in.monitor', 'voice_mic'], toneFromChrome);
const checks = {
  bot_voice_reaches_its_microphone: spoken.voice_mic > HEARD_DB,
  bot_voice_stays_out_of_what_it_hears: spoken['meet_in.monitor'] < SILENT_DB,
  meeting_reaches_what_the_bot_hears: meeting['meet_in.monitor'] > HEARD_DB,
  meeting_stays_out_of_the_bot_microphone: meeting.voice_mic < SILENT_DB,
  meet_chrome_audio_starts_without_a_click: chromeAudioState === 'running',
  meet_chrome_audio_reaches_what_the_bot_hears: chrome['meet_in.monitor'] > HEARD_DB,
  meet_chrome_audio_stays_out_of_the_bot_microphone: chrome.voice_mic < SILENT_DB,
};
const report = { spoken_into_voice_out: spoken, played_into_meet_in: meeting, played_by_meet_chrome: { ...chrome, audio_context: chromeAudioState }, checks };
await fs.writeFile(`${out}/selftest.json`, `${JSON.stringify(report, null, 2)}\n`);
console.log(JSON.stringify(report));
process.exit(Object.values(checks).every(Boolean) ? 0 : 1);

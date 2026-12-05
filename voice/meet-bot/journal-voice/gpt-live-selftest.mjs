// Scripted meeting for GPT-Live: espeak-ng speaks into meet_in as the other participant, the bot answers into voice_out.
// Latency is read from the audio itself (voice_out.monitor): time to first content = end of the question until the answer
// is audible, time to silence = start of an interrupting question until the answer has been quiet for 300 ms.
import fs from 'node:fs/promises';
import { execFile, spawn } from 'node:child_process';
import { promisify } from 'node:util';
import { startGptLive } from './gpt-live-peer.mjs';
import { stopOnEveryExit } from './live-session.mjs';
import { percentile } from './levels.mjs';

const run = promisify(execFile);
const out = process.env.OUT_DIR ?? '/out';
const ACTIVE_DB = -45;
const QUIET_MS = 300;
const QUESTIONS = ['What is TransportKlok?', 'How often do releases go out?', 'What is the journal?', 'Who are you?', 'What do you know about the journal?'];
const DEEP_QUESTION = 'What is the status of task six four four six?';
const LONG_QUESTION = 'Please explain in detail everything you know about the journal and about TransportKlok.';
const INTERRUPTION = 'Sorry, stop. One moment please.';

const events = [];
const levels = [];
await fs.mkdir(out, { recursive: true });
await fs.mkdir('/gl-io', { recursive: true });

const recorder = spawn('parecord', ['--device=voice_out.monitor', '--raw', '--format=s16le', '--rate=16000', '--channels=1', '--latency-msec=10'], { stdio: ['ignore', 'pipe', 'inherit'] });
recorder.stdout.on('data', (chunk) => {
  let sum = 0;
  const samples = Math.floor(chunk.length / 2);
  for (let i = 0; i < samples; i++) sum += (chunk.readInt16LE(i * 2) / 32768) ** 2;
  levels.push({ t: Date.now(), ms: (samples / 16000) * 1000, db: samples ? 10 * Math.log10(sum / samples + 1e-12) : -120 });
});

/** Speaks the text into meet_in and returns when it started and ended. */
async function say(name, text) {
  const file = `${out}/gl-${name}.wav`;
  await run('espeak-ng', ['-v', 'en-us', '-s', '150', '-w', file, text]);
  const startedAt = Date.now();
  await run('paplay', ['--device=meet_in', file]);
  return { startedAt, endedAt: Date.now() };
}

/** The first moment after `from` the bot is audible, or undefined. */
const firstAudible = (from) => levels.find((l) => l.t >= from && l.db > ACTIVE_DB)?.t;

/** The first moment after `from` from which the bot stays quiet for QUIET_MS, or undefined. */
function quietFrom(from) {
  for (let i = 0; i < levels.length; i++) {
    if (levels[i].t < from) continue;
    const window = levels.filter((l) => l.t >= levels[i].t && l.t < levels[i].t + QUIET_MS);
    if (levels[i].t + QUIET_MS <= levels.at(-1).t && window.every((l) => l.db <= ACTIVE_DB)) return levels[i].t;
  }
  return undefined;
}

/** Waits for the bot to be quiet after the moment, so the next question starts clean. */
async function settle() {
  for (let i = 0; i < 100; i++) {
    await new Promise((resolve) => setTimeout(resolve, 200));
    const recent = levels.filter((l) => l.t > Date.now() - 1500);
    if (recent.length && recent.every((l) => l.db <= ACTIVE_DB)) return;
  }
}

let peer;
// A scripted session has no meeting to end it, so it is capped and closed on a signal or an error too.
stopOnEveryExit(() => peer?.stop(), Number(process.env.GPT_LIVE_TEST_SECONDS ?? '240') * 1000);
peer = await startGptLive('/gl-io', (event) => events.push({ ...event, t: Date.now() }));
await new Promise((resolve) => setTimeout(resolve, 3000));
const answers = [];
const firstContent = [];
for (const [index, question] of [...QUESTIONS, DEEP_QUESTION].entries()) {
  const said = await say(`q${index}`, question);
  await new Promise((resolve) => setTimeout(resolve, 6000));
  const audibleAt = firstAudible(said.startedAt);
  const ms = audibleAt ? Math.max(0, audibleAt - said.endedAt) : null;
  if (ms !== null) firstContent.push(ms);
  answers.push({ question, first_content_ms: ms, audible_before_question_ended: audibleAt !== undefined && audibleAt < said.endedAt });
  await settle();
}
const silence = [];
for (let round = 0; round < 3; round++) {
  const long = await say(`long${round}`, LONG_QUESTION);
  await new Promise((resolve) => setTimeout(resolve, 2500));
  const speaking = firstAudible(long.startedAt) !== undefined;
  const startedAt = Date.now();
  const interrupting = say(`stop${round}`, INTERRUPTION);
  await new Promise((resolve) => setTimeout(resolve, 4000));
  const quiet = quietFrom(startedAt);
  if (speaking && quiet) silence.push(quiet - startedAt);
  await interrupting;
  await settle();
}
await peer.stop();
recorder.kill('SIGINT');

const stats = (values, limit) => ({ samples_ms: values.map(Math.round), median_ms: Math.round(percentile(values, 0.5)), p95_ms: Math.round(percentile(values, 0.95)), limit_ms: limit });
const report = {
  first_content: stats(firstContent, 1500),
  time_to_silence: stats(silence, 700),
  answers,
  tool_calls: events.filter((e) => e.event === 'tool_call'),
  errors: events.filter((e) => e.event === 'error').map((e) => e.detail),
  event_types: [...new Set(events.map((e) => e.event))],
};
await fs.writeFile(`${out}/gpt-live-selftest.json`, `${JSON.stringify(report, null, 2)}\n`);
await fs.writeFile(`${out}/gpt-live-events.jsonl`, events.map((e) => JSON.stringify(e)).join('\n'));
console.log(JSON.stringify(report));
process.exit(0);

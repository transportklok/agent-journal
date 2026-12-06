// Recorded round trip without a meeting: espeak-ng speaks into meet_in as the other participant, so the bot hears it as it
// would in a call. Overview questions are answered from the briefing; the deeper question makes the bot call ask_journal,
// which the host (host/questions.sh) hands to the main agent as a journal message and whose reply the bot speaks.
// Writes roundtrip.json (each question, what the bot said, the tool calls and answers) and roundtrip-bot.wav (its voice).
import fs from 'node:fs/promises';
import { execFile, spawn } from 'node:child_process';
import { promisify } from 'node:util';
import { startGptLive } from './gpt-live-peer.mjs';
import { stopOnEveryExit } from './live-session.mjs';

const run = promisify(execFile);
const out = process.env.OUT_DIR ?? '/out';
const OVERVIEW = (process.env.OVERVIEW_QUESTIONS ?? 'What work is in hand right now?|Which questions are waiting for the user?').split('|');
const DEEP = process.env.DEEP_QUESTION ?? 'Please ask the journal: what is the newest log line of task six eight five zero?';
const ANSWER_SECONDS = Number(process.env.ROUNDTRIP_ANSWER_SECONDS ?? '40');
const DEEP_SECONDS = Number(process.env.ASK_JOURNAL_SECONDS ?? '120') + 30;

const events = [];
const turns = [];
await fs.mkdir(out, { recursive: true });
await fs.mkdir('/gl-io', { recursive: true });
const recorder = spawn('parecord', ['--device=voice_out.monitor', '--file-format=wav', `${out}/roundtrip-bot.wav`], { stdio: 'inherit' });

/** What the bot said since the event index, from its output transcript. */
const saidSince = (from) => events.slice(from).filter((e) => e.event === 'session.output_transcript.delta').map((e) => e.detail?.delta ?? '').join('').trim();

/** Speaks the text into meet_in, as someone in the meeting. */
async function ask(name, text) {
  const file = `${out}/rt-${name}.wav`;
  await run('espeak-ng', ['-v', 'en-us', '-s', '150', '-w', file, text]);
  await run('paplay', ['--device=meet_in', file]);
}

/** Waits until the condition holds or the seconds pass. */
async function until(condition, seconds) {
  for (let waited = 0; waited < seconds * 1000 && !condition(); waited += 500) await new Promise((resolve) => setTimeout(resolve, 500));
}

/** Writes roundtrip.json and the events so far, also when the run ends early by its cap, a signal or an error. */
async function writeReport(ended) {
  const report = {
    ended,
    turns,
    tool_calls: events.filter((e) => e.event === 'tool_call'),
    tool_answers: events.filter((e) => e.event === 'tool_answer'),
    event_types: [...new Set(events.map((e) => e.event))],
  };
  await fs.writeFile(`${out}/roundtrip.json`, `${JSON.stringify(report, null, 2)}\n`);
  await fs.writeFile(`${out}/gpt-live-events.jsonl`, events.map((e) => JSON.stringify(e)).join('\n'));
}

let peer;
// A scripted session has no meeting to end it, so it is capped and closed on a signal or an error too, its report written.
stopOnEveryExit(async (reason) => {
  await peer?.stop();
  recorder.kill('SIGINT');
  await writeReport(reason);
}, Number(process.env.GPT_LIVE_TEST_SECONDS ?? '300') * 1000);
peer = await startGptLive('/gl-io', (event) => {
  events.push({ ...event, t: Date.now() });
  console.log(JSON.stringify({ event: event.event, ...(event.event.startsWith('tool') ? event : {}) }));
});
await new Promise((resolve) => setTimeout(resolve, 3000));
for (const [index, question] of OVERVIEW.entries()) {
  const from = events.length;
  await ask(`overview${index}`, question);
  await new Promise((resolve) => setTimeout(resolve, ANSWER_SECONDS * 1000));
  turns.push({ question, kind: 'overview', bot_said: saidSince(from) });
}
const from = events.length;
await ask('deep', DEEP);
await until(() => events.slice(from).some((e) => e.event === 'tool_answer'), DEEP_SECONDS);
const answeredAt = events.length;
await new Promise((resolve) => setTimeout(resolve, ANSWER_SECONDS * 1000));
turns.push({ question: DEEP, kind: 'deeper', bot_said_while_asking: saidSince(from).slice(0, saidSince(from).length - saidSince(answeredAt).length).trim(), bot_said_after_answer: saidSince(answeredAt) });
await peer.stop();
recorder.kill('SIGINT');
await writeReport('done');
console.log(JSON.stringify({ roundtrip: `${out}/roundtrip.json` }));
process.exit(0);

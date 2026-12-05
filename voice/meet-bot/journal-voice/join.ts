// Joins one Meet with upstream's MeetBot, says the test sentence through the virtual microphone, records what the meeting
// says, and writes the states it passed and what it heard to OUT_DIR. With GPT_LIVE=1 the paid GPT-Live session is open only
// while someone else is in the call: it starts once another participant is there and closes, with the bot leaving, when the
// bot is alone, the meeting ends, MAX_SECONDS pass, on an error or on a signal.
import fs from 'node:fs/promises';
import { execFile, spawn, type ChildProcess } from 'node:child_process';
import { promisify } from 'node:util';
import { MeetBot } from '../src/bot/MeetBot.js';
import { pagePhase, othersIn, StateLog, Attendance } from './phase.mjs';
import { startGptLive } from './gpt-live-peer.mjs';
import { LiveSession } from './live-session.mjs';
import { wavLevels, loudestBetween, secondsAbove, silenceWav } from './levels.mjs';

const run = promisify(execFile);
const SPEECH_DB = -45;

/** MeetBot with a look at the page and a way to leave the call. */
class JournalVoiceBot extends MeetBot {
  /** Clicks Continue as guest, the step Meet now puts before the name field, then lets upstream fill the name. */
  // @ts-ignore upstream declares this method private; the join calls it by name
  protected async fillGuestNameIfNeeded(displayName: string): Promise<void> {
    const guest = this.page?.getByRole('button', { name: /continue as guest/i }).first();
    if (guest && (await guest.isVisible().catch(() => false))) {
      await guest.click({ timeout: 5000 }).catch(() => {});
      await new Promise((resolve) => setTimeout(resolve, 1500));
    }
    // @ts-ignore see above
    await super.fillGuestNameIfNeeded(displayName);
  }

  /** What the page shows now. */
  async look(): Promise<{ text: string; inCall: boolean; closed: boolean; participants: number }> {
    if (!this.page || this.page.isClosed()) return { text: '', inCall: false, closed: true, participants: 0 };
    const text = await this.page.locator('body').innerText({ timeout: 5000 }).catch(() => '');
    const inCall = await this.page.getByRole('button', { name: /leave call/i }).first().isVisible().catch(() => false);
    // Meet gives each participant's tiles one data-participant-id, the bot's own included, as upstream's MeetVideoObserver reads them.
    const participants = await this.page
      .locator('[data-participant-id]')
      .evaluateAll((tiles) => new Set(tiles.map((tile) => tile.getAttribute('data-participant-id'))).size)
      .catch(() => 0);
    return { text, inCall, closed: false, participants };
  }

  /** A screenshot of the page, when there is one. */
  async screenshot(path: string): Promise<void> {
    if (this.page && !this.page.isClosed()) await this.page.screenshot({ path }).catch(() => {});
  }

  /** Clicks Join now or Ask to join when the pre-join page is still showing, for a click upstream's join missed. */
  async pressJoin(): Promise<void> {
    const button = this.page?.getByRole('button', { name: /^(join now|ask to join)$/i }).first();
    if (button && (await button.isVisible().catch(() => false))) await button.click({ timeout: 5000 }).catch(() => {});
  }

  /** Clicks Leave call. */
  async leave(): Promise<void> {
    await this.page?.getByRole('button', { name: /leave call/i }).first().click({ timeout: 5000 }).catch(() => {});
  }
}

const out = process.env.OUT_DIR ?? '/out';
const requestedUrl = process.env.MEET_URL ?? '';
// A signed-in account's own language hides the English buttons upstream looks for, so the page is asked in English.
const meetingUrl = requestedUrl && !requestedUrl.includes('hl=') ? `${requestedUrl}${requestedUrl.includes('?') ? '&' : '?'}hl=en` : requestedUrl;
if (!/^https:\/\/meet\.google\.com\/[a-z0-9-]+/.test(meetingUrl)) {
  console.error('MEET_URL must be a https://meet.google.com/... link');
  process.exit(2);
}
const maxSeconds = Number(process.env.MAX_SECONDS ?? '600');
const sayTimes = Number(process.env.SAY_TIMES ?? '3');
const sayGapSeconds = Number(process.env.SAY_GAP_SECONDS ?? '20');
const sentence = process.env.TEST_SENTENCE ?? 'This is Journal Voice. If you can hear this sentence, the bot can speak in this meeting.';
const sentenceWav = `${out}/sentence.wav`;
const heardWav = `${out}/heard.wav`;
const leadInWav = `${out}/lead-in.wav`;

await fs.mkdir(out, { recursive: true });
await fs.writeFile(leadInWav, silenceWav());
await run('espeak-ng', ['-v', 'en-us', '-s', '150', '-w', sentenceWav, sentence]);

const bot = new JournalVoiceBot({
  id: 'journal-voice',
  displayName: process.env.BOT_DISPLAY_NAME ?? 'Journal Voice',
  meetingUrl,
  status: 'created',
});
const states = new StateLog();
const spoke: { from: number; to: number }[] = [];
let recorder: ChildProcess | undefined;
let recordingStartedAt = 0;
let nextSayAt = 0;
let leaveReason: string | undefined;
let failure: unknown;
const attendance = new Attendance();
const deadline = Date.now() + maxSeconds * 1000;

/** Records each state the phase moves the bot into: a line on stdout, a line in states.jsonl and a screenshot. */
async function observe(phase: string): Promise<void> {
  const at = new Date();
  for (const state of states.observe(phase, at)) {
    const line = JSON.stringify({ state, at: at.toISOString(), meeting: meetingUrl });
    console.log(line);
    await fs.appendFile(`${out}/states.jsonl`, `${line}\n`);
    await bot.screenshot(`${out}/state-${state}.png`);
  }
}

/** Writes one event line to stdout and states.jsonl. */
async function note(event: object): Promise<void> {
  const line = JSON.stringify({ ...event, at: new Date().toISOString() });
  console.log(line);
  await fs.appendFile(`${out}/states.jsonl`, `${line}\n`);
}

const live = new LiveSession(async () => {
  await fs.mkdir('/gl-io', { recursive: true });
  return startGptLive('/gl-io', (event: object) => fs.appendFile(`${out}/gpt-live-events.jsonl`, `${JSON.stringify({ ...event, t: Date.now() })}\n`));
}, note);

/** Why the bot should leave now: the deadline or nobody else in the call; undefined while it stays. */
function reasonToLeave(): string | undefined {
  if (Date.now() >= deadline) return 'max-seconds';
  return attendance.leaveReason();
}

/** Says the test sentence into the bot's microphone after a silent lead-in, and keeps when, in seconds of the recording. */
async function say(): Promise<void> {
  await run('paplay', ['--device=voice_out', leadInWav]);
  const from = (Date.now() - recordingStartedAt) / 1000;
  await run('paplay', ['--device=voice_out', sentenceWav]);
  spoke.push({ from, to: (Date.now() - recordingStartedAt) / 1000 });
}

for (const signal of ['SIGTERM', 'SIGINT'] as const) {
  process.once(signal, async () => {
    leaveReason = `signal ${signal}`;
    await live.close(leaveReason);
    await bot.close().catch(() => {});
    process.exit(143);
  });
}

try {
  await bot.join({ camera: false, microphone: true });
  console.log(JSON.stringify({ upstream_status: bot.record.status, error: bot.record.error ?? null }));
  // A signed-in profile never sees the guest name field: reaching it means the Google login expired, so the bot leaves
  // at once and says so instead of knocking as a guest.
  if (process.env.EXPECT_SIGNED_IN !== '0' && bot.getLogs().some((entry: { message: string }) => entry.message === 'Filled guest name')) {
    await observe('login-expired');
  }

  while (bot.record.status !== 'failed' && !states.has('ended')) {
    await bot.pressJoin();
    const seen = await bot.look();
    await observe(pagePhase(seen));
    if (states.has('ended')) break;
    if (states.has('joined')) {
      const others = othersIn(seen);
      if (others !== attendance.others) await note({ others });
      attendance.see(others);
    }
    if (states.has('joined') && !recorder) {
      recorder = spawn('parecord', ['--device=meet_in.monitor', '--file-format=wav', heardWav], { stdio: 'inherit' });
      recordingStartedAt = Date.now();
      nextSayAt = Date.now() + 3000;
      await bot.ensureMicrophoneEnabled().catch(() => {});
    }
    if (process.env.GPT_LIVE === '1' && attendance.othersPresent() && !live.isOpen()) await live.open();
    if (recorder && spoke.length < sayTimes && Date.now() >= nextSayAt) {
      await say();
      nextSayAt = Date.now() + sayGapSeconds * 1000;
    }
    leaveReason = reasonToLeave();
    if (leaveReason) {
      await note({ leaving: leaveReason });
      await live.close(leaveReason);
      await bot.leave();
      await new Promise((resolve) => setTimeout(resolve, 3000));
      await observe(pagePhase(await bot.look()));
      if (!states.has('ended')) {
        await bot.close();
        await observe('closed');
      }
      break;
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
} catch (error) {
  failure = error;
  console.error(error);
} finally {
  leaveReason ??= states.has('ended') ? 'meeting-ended' : failure ? 'error' : 'join-failed';
  await live.close(leaveReason);
}

if (recorder && recorder.exitCode === null) {
  recorder.kill('SIGINT');
  await new Promise((resolve) => recorder!.once('exit', resolve));
}
await bot.close().catch(() => {});
await fs.cp('tmp/artifacts', `${out}/upstream-artifacts`, { recursive: true }).catch(() => {});

const levels = recorder ? wavLevels(await fs.readFile(heardWav)) : [];
const loudestDuringOwnSpeech = Math.max(-120, ...spoke.map((s) => loudestBetween(levels, s.from, s.to)));
const report = {
  meeting: meetingUrl,
  upstream: { status: bot.record.status, error: bot.record.error ?? null, logs: bot.getLogs().slice(-30) },
  states: states.entries,
  left_because: leaveReason,
  error: failure ? String(failure) : null,
  sentence,
  spoke,
  heard: {
    seconds_recorded: levels.length ? levels[levels.length - 1].until : 0,
    seconds_of_speech: secondsAbove(levels, SPEECH_DB),
    loudest_db: Math.max(-120, ...levels.map((level) => level.db)),
    loudest_during_own_speech_db: loudestDuringOwnSpeech,
    speech_threshold_db: SPEECH_DB,
  },
  bot_heard_itself: loudestDuringOwnSpeech > SPEECH_DB,
};
await fs.writeFile(`${out}/report.json`, `${JSON.stringify(report, null, 2)}\n`);
console.log(JSON.stringify({ report: `${out}/report.json`, states: states.entries.map((e) => e.state) }));
process.exit(!failure && states.has('joined') && states.has('ended') ? 0 : 1);

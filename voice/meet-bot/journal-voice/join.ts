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
import { LiveSession, stopOnEveryExit } from './live-session.mjs';
import { pageUrl, takeRequest, TAB_TITLE } from './presenting.mjs';
import { wavLevels, loudestBetween, secondsAbove, silenceWav } from './levels.mjs';
import { callToJoin, secondsSinceCall } from './handover.mjs';
import { dropStoredPages } from './profile.mjs';

const run = promisify(execFile);
const SPEECH_DB = -45;

/** MeetBot with a look at the page and a way to leave the call. */
class JournalVoiceBot extends MeetBot {
  /** Goes straight to the Meet: upstream's google.com warm-up costs seconds and, when it times out, the whole join. */
  // @ts-ignore upstream declares this method private; the join calls it by name
  protected async warmupGoogle(): Promise<void> {}

  /** Waits at most a second and a half: upstream's seconds-long human-like pauses only delay the join, and the bot's loop reads the call's state each second after it. */
  // @ts-ignore upstream declares this method private; the join calls it by name
  protected async randomWait(minMs: number, maxMs: number): Promise<void> {
    await this.page?.waitForTimeout(Math.min(minMs, 1500));
  }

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
    if (button && (await button.isVisible().catch(() => false))) return button.click({ timeout: 5000 }).catch(() => {});
    // The same Google account already in the call (often the user as admin@): Switch here would take that seat away, so
    // the bot joins beside it instead.
    const other = this.page?.getByRole('button', { name: /other ways to join/i }).first();
    if (!other || !(await other.isVisible().catch(() => false))) return;
    await other.click({ timeout: 5000 }).catch(() => {});
    await this.page?.getByRole('menuitem', { name: /join here too/i }).or(this.page.getByRole('button', { name: /join here too/i })).first().click({ timeout: 5000 }).catch(() => {});
  }

  /** Opens the Journal page as a tab titled for Chrome's tab auto-select and presents it with Meet's Present button. */
  async present(url: string, name: string): Promise<boolean> {
    if (!this.page) return false;
    const tab = await this.page.context().newPage();
    await tab.goto(url, { waitUntil: 'domcontentloaded' }).catch(() => {});
    await tab.evaluate(([title, label]) => {
      document.title = title;
      new MutationObserver(() => document.title !== title && (document.title = title)).observe(document.querySelector('title') ?? document.head, { childList: true, subtree: true });
      const badge = Object.assign(document.createElement('div'), { textContent: label });
      badge.style.cssText = 'position:fixed;top:8px;right:8px;z-index:99999;padding:6px 10px;border-radius:6px;background:#1a73e8;color:#fff;font:600 14px sans-serif';
      document.body.append(badge);
    }, [TAB_TITLE, `Journal: ${name}`]);
    await this.page.bringToFront();
    await this.page.getByRole('button', { name: /present now|share screen/i }).first().click({ timeout: 5000 }).catch(() => {});
    await this.page.getByRole('menuitem', { name: /a tab/i }).first().click({ timeout: 3000 }).catch(() => {});
    return this.page.getByRole('button', { name: /stop presenting/i }).first().isVisible({ timeout: 8000 }).catch(() => false);
  }

  /** Stops presenting and closes the Journal tab. */
  async stopPresenting(): Promise<void> {
    await this.page?.getByRole('button', { name: /stop presenting/i }).first().click({ timeout: 5000 }).catch(() => {});
    for (const tab of this.page?.context().pages() ?? []) if (tab !== this.page && (await tab.title().catch(() => '')) === TAB_TITLE) await tab.close().catch(() => {});
  }

  /** Clicks Leave call. */
  async leave(): Promise<void> {
    await this.page?.getByRole('button', { name: /leave call/i }).first().click({ timeout: 5000 }).catch(() => {});
  }
}

const out = process.env.OUT_DIR ?? '/out';
const call = await callToJoin(process.env);
await dropStoredPages(process.env.PROFILE_DIR!);
const requestedUrl = call.meet ?? '';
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
    const line = JSON.stringify({ state, at: at.toISOString(), meeting: meetingUrl, since_call_s: secondsSinceCall(call.openedAt, at) });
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
  return startGptLive('/gl-io', (event: { event: string }) => {
    // The session has started: the bot now hears the meeting and speaks into it, which the waiting tab waits for.
    if (event.event === 'session.started') console.log(JSON.stringify({ state: 'live', at: new Date().toISOString(), meeting: meetingUrl }));
    return fs.appendFile(`${out}/gpt-live-events.jsonl`, `${JSON.stringify({ ...event, t: Date.now() })}\n`);
  });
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

// A signal, an uncaught error or a stuck run past its deadline closes the session and the bot before the process ends.
stopOnEveryExit(async (reason: string) => {
  leaveReason ??= reason;
  await live.close(leaveReason);
  await bot.close().catch(() => {});
}, (maxSeconds + 60) * 1000);

try {
  await bot.join({ camera: false, microphone: true });
  // A page that failed to load on a network error (a busy host) is loaded once more before the bot gives up.
  if (bot.record.status === 'failed' && /net::ERR_/.test(bot.record.error ?? '')) await bot.join({ camera: false, microphone: true });
  if (bot.record.status === 'failed') {
    await bot.pressJoin();
    await new Promise((resolve) => setTimeout(resolve, 6000));
  }
  console.log(JSON.stringify({ upstream_status: bot.record.status, error: bot.record.error ?? null }));
  // A signed-in profile never sees the guest name field: reaching it means the Google login expired, so the bot leaves
  // at once and says so instead of knocking as a guest.
  if (process.env.EXPECT_SIGNED_IN !== '0' && bot.getLogs().some((entry: { message: string }) => entry.message === 'Filled guest name')) {
    await observe('login-expired');
  }

  while ((bot.record.status !== 'failed' || (await bot.look()).inCall) && !states.has('ended')) {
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
    if (await fs.rm('/gl-io/snapshot').then(() => true, () => false)) await bot.screenshot(`${out}/snapshot-${Date.now()}.png`);
    const request = states.has('joined') ? takeRequest('/gl-io') : undefined;
    if (request?.page !== undefined) {
      await bot.stopPresenting();
      const presented = await bot.present(pageUrl(process.env.JOURNAL_URL ?? 'http://127.0.0.1:8421', request.page), request.page);
      console.log(JSON.stringify({ presenting: request.page, shown: presented, at: new Date().toISOString() }));
      await bot.screenshot(`${out}/presenting-${request.page}.png`);
    } else if (request) {
      await bot.stopPresenting();
      console.log(JSON.stringify({ presenting: null, at: new Date().toISOString() }));
      await bot.screenshot(`${out}/presenting-stopped.png`);
    }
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

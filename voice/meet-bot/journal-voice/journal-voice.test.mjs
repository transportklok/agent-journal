import { test } from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { LiveSession, stopOnEveryExit, ToolBudget } from './live-session.mjs';
import { pagePhase, StateLog, othersIn, Attendance } from './phase.mjs';
import fs from 'node:fs';
import os from 'node:os';
import { askJournal, NO_ANSWER } from './journal-ask.mjs';
import { answerToolCall, sessionBody, CHECKING, TOOL_BUDGET_SPENT } from './delegation.mjs';
import { requestPresenting, takeRequest, pageUrl } from './presenting.mjs';
import { wavLevels, loudestBetween, secondsAbove, toneWav, silenceWav, percentile, recordersListed, FLOOR_DB } from './levels.mjs';

const look = (text, inCall = false, closed = false) => ({ text, inCall, closed });

test('the Meet page is read as lobby, in-call, denied, ended or closed', () => {
  assert.equal(pagePhase(look('Asking to join...')), 'lobby');
  assert.equal(pagePhase(look('Please wait until a meeting host brings you into the call', true)), 'in-call');
  assert.equal(pagePhase(look("You can't join this call. Someone in the call denied your request")), 'denied');
  assert.equal(pagePhase(look('You left the meeting. Rejoin. Return to home screen')), 'ended');
  assert.equal(pagePhase(look("You've been removed from the meeting", true)), 'ended');
  assert.equal(pagePhase(look('', false, true)), 'closed');
  assert.equal(pagePhase(look('Getting ready...')), 'unknown');
});

test('a guest passes lobby, admitted, joined and ended, each once', () => {
  const states = new StateLog();
  const seen = ['unknown', 'lobby', 'lobby', 'in-call', 'in-call', 'ended', 'in-call'].flatMap((p) => states.observe(p));
  assert.deepEqual(seen, ['lobby', 'admitted', 'joined', 'ended']);
  assert.deepEqual(states.entries.map((e) => e.state), seen);
});

test('a bot let straight in is joined without lobby or admitted', () => {
  const states = new StateLog();
  const seen = ['in-call', 'closed'].flatMap((p) => states.observe(p));
  assert.deepEqual(seen, ['joined', 'ended']);
});

test('a guest nobody lets in is denied and ended, never joined', () => {
  const states = new StateLog();
  const seen = ['lobby', 'denied'].flatMap((p) => states.observe(p));
  assert.deepEqual(seen, ['lobby', 'denied', 'ended']);
  assert.equal(states.has('joined'), false);
});

test('a tone is loud, silence is the floor, and windows place it in time', () => {
  const tone = wavLevels(toneWav(1, 440, 8000, 0.5));
  assert.equal(tone.length, 2);
  assert.ok(Math.abs(tone[0].db - 20 * Math.log10(0.5 / Math.SQRT2)) < 0.2);
  const silent = wavLevels(toneWav(1, 440, 8000, 0));
  assert.ok(silent.every((level) => level.db === FLOOR_DB));
  const levels = [{ seconds: 0, until: 0.5, db: -90 }, { seconds: 0.5, until: 1, db: -20 }, { seconds: 1, until: 1.5, db: -95 }];
  assert.equal(loudestBetween(levels, 0, 0.4), -90);
  assert.equal(loudestBetween(levels, 0.4, 0.6), -20);
  assert.equal(loudestBetween(levels, 3, 4), FLOOR_DB);
  assert.equal(secondsAbove(levels, -45), 0.5);
});

test('a recording cut off before its header was finished is read to its end', () => {
  const wav = toneWav(0.5, 440, 8000);
  wav.writeUInt32LE(0x7fffffff, 40);
  assert.equal(wavLevels(wav).length, 1);
});

test('the self-test plays only once every recorder is listed by PulseAudio', () => {
  assert.equal(recordersListed('', 2), false);
  assert.equal(recordersListed('3\t1\t5\tprotocol-native.c\ts16le 2ch 44100Hz\n', 2), false);
  assert.equal(recordersListed('3\t1\t5\tx\n4\t2\t6\tx\n', 2), true);
});

test('the lead-in is a silent WAV of the asked length', () => {
  const levels = wavLevels(silenceWav(1, 8000));
  assert.equal(levels.length, 2);
  assert.ok(levels.every((level) => level.db === FLOOR_DB));
});

test('median and p95 are nearest-rank values of the samples', () => {
  assert.equal(percentile([300, 100, 200], 0.5), 200);
  assert.equal(percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.95), 10);
  assert.ok(Number.isNaN(percentile([], 0.5)));
});

test('a delegated question is left for the host and the answer it puts back is what the bot speaks', async () => {
  const io = fs.mkdtempSync(`${os.tmpdir()}/gl-io-`);
  const asked = askJournal(io, 'call/1', 'Is release week 48 on staging?', 5000, 10);
  await new Promise((resolve) => setTimeout(resolve, 30));
  assert.deepEqual(JSON.parse(fs.readFileSync(`${io}/questions/call_1.json`, 'utf8')), { id: 'call_1', question: 'Is release week 48 on staging?' });
  fs.mkdirSync(`${io}/answers`);
  fs.writeFileSync(`${io}/answers/call_1.txt`, 'Yes, since this morning.\n');
  assert.equal(await asked, 'Yes, since this morning.');
});

test('a delegated question the journal does not answer in time is said to be passed on', async () => {
  const io = fs.mkdtempSync(`${os.tmpdir()}/gl-io-`);
  assert.equal(await askJournal(io, 'call_2', 'Who is on call?', 50, 10), NO_ANSWER);
});

test("Google refusing the bot ('You can't join this video call') is told as denied, not as a call that ended", () => {
  assert.equal(pagePhase(look("You can't join this video call. Return to home screen. Your meeting is safe")), 'denied');
});

test('a signed-in profile that reaches Meet as a guest is told as an expired login and ends there', () => {
  const states = new StateLog();
  const seen = ['unknown', 'login-expired', 'lobby', 'in-call'].flatMap((p) => states.observe(p));
  assert.deepEqual(seen, ['login_expired', 'ended']);
});

test('the others in the call are the distinct participants less the bot, none on the alone notice, unknown without either', () => {
  assert.equal(othersIn({ text: '', participants: 3 }), 2);
  assert.equal(othersIn({ text: '', participants: 1 }), 0);
  assert.equal(othersIn({ text: "You're the only one here", participants: 2 }), 0);
  assert.equal(othersIn({ text: 'Getting ready...', participants: 0 }), null);
});

test('the paid session may open only once someone else is in the call', () => {
  const attendance = new Attendance();
  assert.equal(attendance.othersPresent(), false);
  attendance.see(null, 0);
  assert.equal(attendance.othersPresent(), false);
  attendance.see(0, 1000);
  assert.equal(attendance.othersPresent(), false);
  attendance.see(1, 2000);
  assert.equal(attendance.othersPresent(), true);
});

test('the bot leaves once it has been alone for the grace after the others left, not on a moment alone', () => {
  const attendance = new Attendance({ graceMs: 10_000, waitMs: 120_000 });
  attendance.see(2, 0);
  attendance.see(0, 5000);
  assert.equal(attendance.leaveReason(14_999), undefined);
  attendance.see(1, 15_000);
  assert.equal(attendance.leaveReason(30_000), undefined);
  attendance.see(0, 40_000);
  assert.equal(attendance.leaveReason(50_000), 'alone');
});

test('a call the page stops showing after the user was in it counts as alone, so the bot leaves after the grace', () => {
  const attendance = new Attendance({ graceMs: 10_000, waitMs: 120_000 });
  attendance.see(1, 0);
  attendance.see(null, 5000);
  assert.equal(attendance.leaveReason(14_999), undefined);
  assert.equal(attendance.othersPresent(), false);
  attendance.see(null, 20_000);
  assert.equal(attendance.leaveReason(20_000), 'alone');
});

test('a bot nobody joins leaves after the wait, and an unread call never sends it away', () => {
  const alone = new Attendance({ graceMs: 10_000, waitMs: 120_000 });
  alone.see(0, 0);
  assert.equal(alone.leaveReason(119_999), undefined);
  assert.equal(alone.leaveReason(120_000), 'nobody-came');
  const unread = new Attendance({ graceMs: 10_000, waitMs: 120_000 });
  unread.see(null, 0);
  assert.equal(unread.leaveReason(600_000), undefined);
  assert.equal(new Attendance().leaveReason(600_000), undefined);
});

/** A fake paid session that counts its starts and stops. */
function fakeStart(counts, { fail = false, delayMs = 0 } = {}) {
  return async () => {
    counts.starts++;
    await new Promise((resolve) => setTimeout(resolve, delayMs));
    if (fail) throw new Error('no answer.sdp');
    return { stop: async () => { counts.stops++; } };
  };
}

test('the paid session opens once and is stopped exactly once however often it is closed', async () => {
  const counts = { starts: 0, stops: 0 };
  const notes = [];
  const live = new LiveSession(fakeStart(counts), (event) => notes.push(event));
  await live.open();
  await live.open();
  assert.equal(live.isOpen(), true);
  await live.close('alone');
  await live.close('error');
  assert.deepEqual(counts, { starts: 1, stops: 1 });
  assert.equal(live.isOpen(), false);
  assert.deepEqual(notes, [{ gpt_live: 'started' }, { gpt_live: 'stopped', reason: 'alone' }]);
});

test('the last participant leaving closes the paid session and sends the bot away within 15 seconds', async () => {
  const counts = { starts: 0, stops: 0 };
  const notes = [];
  const live = new LiveSession(fakeStart(counts), (event) => notes.push(event));
  const attendance = new Attendance();
  const lastLeftAt = 60_000;
  let leftAt;
  for (let at = 0; at <= 120_000 && leftAt === undefined; at += 1000) {
    attendance.see(at < lastLeftAt ? 2 : 0, at);
    if (attendance.othersPresent() && !live.isOpen()) await live.open();
    const reason = attendance.leaveReason(at);
    if (reason) {
      assert.equal(reason, 'alone');
      await live.close(reason);
      leftAt = at;
    }
  }
  assert.ok(leftAt !== undefined, 'the bot never left');
  assert.ok(leftAt - lastLeftAt <= 15_000, `left ${leftAt - lastLeftAt} ms after the last participant`);
  assert.deepEqual(counts, { starts: 1, stops: 1 });
  assert.equal(live.isOpen(), false);
  assert.deepEqual(notes, [{ gpt_live: 'started' }, { gpt_live: 'stopped', reason: 'alone' }]);
});

test('a close during the start waits for it and stops the session it opened', async () => {
  const counts = { starts: 0, stops: 0 };
  const live = new LiveSession(fakeStart(counts, { delayMs: 20 }));
  const opening = live.open();
  await live.close('signal SIGTERM');
  await opening;
  assert.deepEqual(counts, { starts: 1, stops: 1 });
  assert.equal(live.isOpen(), false);
});

test('a start that fails leaves no session open and throws, and a close after it stops nothing', async () => {
  const counts = { starts: 0, stops: 0 };
  const live = new LiveSession(fakeStart(counts, { fail: true }));
  await assert.rejects(live.open(), /no answer.sdp/);
  assert.equal(live.isOpen(), false);
  await live.close('error');
  assert.deepEqual(counts, { starts: 1, stops: 0 });
});

test('a stop that throws still counts the session as closed', async () => {
  const live = new LiveSession(async () => ({ stop: async () => { throw new Error('browser gone'); } }));
  await live.open();
  await live.close('meeting-ended');
  assert.equal(live.isOpen(), false);
});

test('asking to see a Journal page leaves a request to present it, a request to stop ends it, and an unknown page is refused', () => {
  const io = fs.mkdtempSync(`${os.tmpdir()}/gl-io-`);
  assert.equal(requestPresenting(io, { page: 'tasks' }), "Presenting the Journal's tasks page now.");
  assert.deepEqual(takeRequest(io), { page: 'tasks' });
  assert.equal(takeRequest(io), undefined);
  requestPresenting(io, {});
  assert.deepEqual(takeRequest(io), {});
  assert.match(requestPresenting(io, { page: 'secrets' }), /no Journal page called secrets/);
  assert.equal(takeRequest(io), undefined);
  assert.equal(pageUrl('http://127.0.0.1:8421/', 'plans'), 'http://127.0.0.1:8421/#/plans');
});

/** A stand-in for process that records the exit code instead of exiting. */
function fakeProcess() {
  const proc = new EventEmitter();
  proc.exits = [];
  proc.exit = (code) => proc.exits.push(code);
  return proc;
}

test('a scripted session is stopped and the process ends once the cap passes', async () => {
  const proc = fakeProcess();
  const stopped = [];
  stopOnEveryExit((reason) => { stopped.push(reason); }, 20, proc);
  await new Promise((resolve) => setTimeout(resolve, 60));
  assert.deepEqual(stopped, ['cap']);
  assert.deepEqual(proc.exits, [124]);
});

test('a signal or an uncaught error stops the session once, and the cap then never fires', async () => {
  for (const [event, reason, code] of [['SIGTERM', 'signal SIGTERM', 143], ['SIGINT', 'signal SIGINT', 130], ['uncaughtException', 'error', 1], ['unhandledRejection', 'error', 1]]) {
    const proc = fakeProcess();
    const stopped = [];
    const error = console.error;
    console.error = () => {};
    stopOnEveryExit(async (why) => { stopped.push(why); }, 40, proc);
    proc.emit(event, new Error('boom'));
    proc.emit('SIGTERM');
    await new Promise((resolve) => setTimeout(resolve, 80));
    console.error = error;
    assert.deepEqual(stopped, [reason], event);
    assert.deepEqual(proc.exits, [code], event);
  }
});

test('a stop that throws still ends the process', async () => {
  const proc = fakeProcess();
  stopOnEveryExit(() => { throw new Error('browser gone'); }, 1000, proc);
  proc.emit('SIGTERM');
  await new Promise((resolve) => setTimeout(resolve, 20));
  assert.deepEqual(proc.exits, [143]);
});

test('a session answers delegated tool calls only up to its budget', () => {
  const tools = new ToolBudget(2);
  assert.deepEqual([tools.take(), tools.take(), tools.take(), tools.take()], [true, true, false, false]);
  assert.equal(new ToolBudget(0).take(), false);
});

/** A realtime session stand-in: records each client event the bot sends, with the moment it was sent. */
function fakeSession() {
  const sent = [];
  return { sent, send: async (event) => { sent.push(event); }, log: () => {} };
}

const askCall = (id) => ({ type: 'function_call', name: 'ask_journal', call_id: id, arguments: JSON.stringify({ question: 'What is the newest log line of task 6850?' }) });

test('the session is told the briefing, which answers overview questions itself and delegates only details', () => {
  const briefing = fs.readFileSync(new URL('./briefing.md', import.meta.url), 'utf8');
  const body = sessionBody(briefing, 'v=0', 'gpt-live-1.1', 'gpt-5.6-terra');
  assert.equal(body.session.instructions, briefing);
  assert.match(briefing, /Answer every overview question yourself from the journal's briefing below, without calling a tool: what work is in hand/);
  assert.match(briefing, /Call the tool ask_journal only when someone asks you to ask the journal, or for a detail the briefing does not hold/);
  assert.doesNotMatch(briefing, /status of a task, a release, a customer or any detail not written here, call the tool/);
  assert.deepEqual(body.session.delegation.responses.tools.map((t) => t.name), ['ask_journal', 'present_journal', 'stop_presenting']);
  assert.match(body.session.delegation.responses.tools[0].description, /never for an overview the briefing gives/);
});

test('a delegated question is spoken as being checked at once, before the journal answers, and the answer is spoken', async () => {
  const io = fs.mkdtempSync(`${os.tmpdir()}/gl-io-`);
  const session = fakeSession();
  const answering = answerToolCall(askCall('call_9'), { ioDir: io, tools: new ToolBudget(8), send: session.send, log: session.log, waitMs: 5000 });
  await new Promise((resolve) => setTimeout(resolve, 50));
  assert.deepEqual(session.sent, [{ type: 'response.create', response: { instructions: CHECKING } }]);
  fs.mkdirSync(`${io}/answers`);
  fs.writeFileSync(`${io}/answers/call_9.txt`, 'Worker 6374 clocked in.\n');
  await answering;
  assert.deepEqual(session.sent.slice(1), [
    { type: 'response.item.create', item: { type: 'function_call_output', call_id: 'call_9', output: 'Worker 6374 clocked in.' } },
    { type: 'response.create' },
  ]);
});

test('a delegated question nobody answers in time is spoken as passed on, never left silent', async () => {
  const io = fs.mkdtempSync(`${os.tmpdir()}/gl-io-`);
  const session = fakeSession();
  await answerToolCall(askCall('call_10'), { ioDir: io, tools: new ToolBudget(8), send: session.send, log: session.log, waitMs: 50 });
  assert.deepEqual(session.sent.map((e) => e.item?.output ?? e.response?.instructions ?? e.type), [CHECKING, NO_ANSWER, 'response.create']);
});

test('a delegated question past the budget is answered from the briefing without asking the journal', async () => {
  const io = fs.mkdtempSync(`${os.tmpdir()}/gl-io-`);
  const session = fakeSession();
  await answerToolCall(askCall('call_11'), { ioDir: io, tools: new ToolBudget(0), send: session.send, log: session.log, waitMs: 50 });
  assert.deepEqual(session.sent, [{ type: 'response.item.create', item: { type: 'function_call_output', call_id: 'call_11', output: TOOL_BUDGET_SPENT } }]);
  assert.equal(fs.existsSync(`${io}/questions`), false);
});

test('a bot started with MEET_URL joins it at once, and a standby bot waits for the handover the host writes', async () => {
  const { callToJoin, secondsSinceCall } = await import('./handover.mjs');
  assert.deepEqual(await callToJoin({ MEET_URL: 'https://meet.google.com/abc-defg-hij', CALL_OPENED_AT: '1796572079.5' }), { meet: 'https://meet.google.com/abc-defg-hij', openedAt: 1796572079500 });
  assert.deepEqual(await callToJoin({ MEET_URL: 'https://meet.google.com/abc-defg-hij' }), { meet: 'https://meet.google.com/abc-defg-hij', openedAt: undefined });
  const file = `${fs.mkdtempSync(`${os.tmpdir()}/handover-`)}/handover.json`;
  const waiting = callToJoin({}, file, 10);
  setTimeout(() => fs.writeFileSync(file, JSON.stringify({ meet: 'https://meet.google.com/xyz-abcd-efg', opened_at: 100 })), 50);
  assert.deepEqual(await waiting, { meet: 'https://meet.google.com/xyz-abcd-efg', openedAt: 100000 });
  assert.equal(secondsSinceCall(100000, new Date(123456)), 23.5);
  assert.equal(secondsSinceCall(undefined, new Date()), undefined);
});

test("the profile's service workers and caches are dropped before a join and its cookies, the login, are kept", async () => {
  const { dropStoredPages } = await import('./profile.mjs');
  const profile = fs.mkdtempSync(`${os.tmpdir()}/profile-`);
  for (const folder of ['Default/Service Worker/ScriptCache', 'Default/Cache/Cache_Data', 'Default/Code Cache/js']) fs.mkdirSync(`${profile}/${folder}`, { recursive: true });
  fs.writeFileSync(`${profile}/Default/Cookies`, 'login');
  await dropStoredPages(profile);
  assert.deepEqual(fs.readdirSync(`${profile}/Default`), ['Cookies']);
});

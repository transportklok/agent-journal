import { test } from 'node:test';
import assert from 'node:assert/strict';
import { pagePhase, StateLog } from './phase.mjs';
import fs from 'node:fs';
import os from 'node:os';
import { askJournal, NO_ANSWER } from './journal-ask.mjs';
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

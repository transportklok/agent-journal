// What the Meet page shows, read as the bot's states: lobby, admitted, joined and ended (denied when nobody lets it in,
// login_expired when a profile that should be signed in reaches Meet as a guest).

const LOBBY = [
  'asking to join',
  'you asked to join',
  'waiting for someone in the call to let you in',
  'someone in the call will let you in',
  'you will join the call when someone lets you in',
];

const DENIED = [
  "you can't join this call",
  "you can't join this video call",
  'denied your request',
  'no one responded to your request',
  "your request to join wasn't accepted",
];

const ENDED = [
  'you left the meeting',
  "you've left the meeting",
  'the call has ended',
  'this call has ended',
  "you've been removed from the meeting",
  'you have been removed from the meeting',
  'return to home screen',
];

/** The phase a look at the page shows: closed, denied, ended, in-call, lobby or unknown. */
export function pagePhase({ text, inCall, closed }) {
  if (closed) return 'closed';
  const said = text.toLowerCase();
  if (DENIED.some((hint) => said.includes(hint))) return 'denied';
  if (ENDED.some((hint) => said.includes(hint))) return 'ended';
  if (inCall) return 'in-call';
  if (LOBBY.some((hint) => said.includes(hint))) return 'lobby';
  return 'unknown';
}

/** The states the bot has passed, each once and in order, from the phases it saw. */
export class StateLog {
  entries = [];

  /** Records the states a phase moves the bot into, and returns them. */
  observe(phase, at = new Date()) {
    if (this.has('ended')) return [];
    const next = [];
    if (phase === 'lobby' && !this.has('lobby') && !this.has('joined')) next.push('lobby');
    if (phase === 'in-call') {
      if (this.has('lobby') && !this.has('admitted')) next.push('admitted');
      if (!this.has('joined')) next.push('joined');
    }
    if (phase === 'denied') next.push('denied', 'ended');
    if (phase === 'login-expired') next.push('login_expired', 'ended');
    if (phase === 'ended' || phase === 'closed') next.push('ended');
    const time = at.toISOString();
    for (const state of next) this.entries.push({ state, at: time });
    return next;
  }

  /** Whether the bot has passed the state. */
  has(state) {
    return this.entries.some((entry) => entry.state === state);
  }
}

const ALONE = ["you're the only one here", 'you are the only one here', 'no one else is here'];

/** How many others the call shows besides the bot, from the distinct participant tiles and Meet's alone notice; null when the page shows neither. */
export function othersIn({ text, participants }) {
  const said = text.toLowerCase();
  if (ALONE.some((hint) => said.includes(hint))) return 0;
  if (participants > 0) return participants - 1;
  return null;
}

/** Who has been in the call with the bot, and when the bot should leave because nobody is (left). */
export class Attendance {
  /** Milliseconds the bot is alone after others were there before it leaves, so a tile redrawn for a moment is not a goodbye. */
  graceMs;

  /** Milliseconds the bot waits after joining for anyone else to come. */
  waitMs;

  joinedAt = undefined;
  hadOthers = false;
  aloneSince = undefined;
  others = null;

  constructor({ graceMs = 10_000, waitMs = 120_000 } = {}) {
    this.graceMs = graceMs;
    this.waitMs = waitMs;
  }

  /** Records one look at the call: the number of others in it, or null when the page did not show it, which counts as nobody once others have been there. */
  see(others, at = Date.now()) {
    this.joinedAt ??= at;
    if (others === null && this.hadOthers) others = 0;
    this.others = others;
    if (others > 0) {
      this.hadOthers = true;
      this.aloneSince = undefined;
      return;
    }
    if (others === 0) this.aloneSince ??= at;
  }

  /** Whether someone besides the bot is in the call now. */
  othersPresent() {
    return this.others > 0;
  }

  /** Why the bot should leave now, alone or nobody-came, or undefined while it should stay or the call is not read yet. */
  leaveReason(at = Date.now()) {
    if (this.joinedAt === undefined) return undefined;
    if (this.hadOthers) return this.aloneSince !== undefined && at - this.aloneSince >= this.graceMs ? 'alone' : undefined;
    return this.others === 0 && at - this.joinedAt >= this.waitMs ? 'nobody-came' : undefined;
  }
}

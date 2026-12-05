// The one paid GPT-Live session of a meeting: opened at most once at a time, and closed exactly once, also mid-start.

/** Holds the paid session so every way out of the meeting closes it. */
export class LiveSession {
  /** Starts the session and resolves to something with stop(). */
  start;

  /** Receives { gpt_live: 'started' | 'stopped', reason } events. */
  note;

  session = undefined;
  opening = undefined;

  constructor(start, note = () => {}) {
    this.start = start;
    this.note = note;
  }

  /** Whether a session is open or opening. */
  isOpen() {
    return this.session !== undefined || this.opening !== undefined;
  }

  /** Opens the session unless one is open or opening; a start that fails leaves none open and throws. */
  async open() {
    if (this.isOpen()) return;
    this.opening = this.start();
    try {
      this.session = await this.opening;
    } finally {
      this.opening = undefined;
    }
    await this.note({ gpt_live: 'started' });
  }

  /** Stops the session, waiting for one still starting; does nothing when none is open. */
  async close(reason) {
    await this.opening?.catch(() => {});
    const session = this.session;
    this.session = undefined;
    if (!session) return;
    await session.stop().catch(() => {});
    await this.note({ gpt_live: 'stopped', reason });
  }
}

/** Runs `stop(reason)` and exits when the cap passes, on SIGTERM or SIGINT, and on an uncaught error; returns a disarm. */
export function stopOnEveryExit(stop, capMs, proc = process) {
  let ending = false;
  const end = async (reason, code) => {
    if (ending) return;
    ending = true;
    clearTimeout(timer);
    await Promise.resolve().then(() => stop(reason)).catch(() => {});
    proc.exit(code);
  };
  const timer = setTimeout(() => end('cap', 124), capMs);
  proc.once('SIGTERM', () => end('signal SIGTERM', 143));
  proc.once('SIGINT', () => end('signal SIGINT', 130));
  proc.once('uncaughtException', (error) => { console.error(error); end('error', 1); });
  proc.once('unhandledRejection', (error) => { console.error(error); end('error', 1); });
  return () => clearTimeout(timer);
}

/** How many delegated tool calls one session may still answer, each of which bills the responses model. */
export class ToolBudget {
  /** Tool calls left. */
  left;

  constructor(max) {
    this.left = max;
  }

  /** Spends one call; false once the budget is spent. */
  take() {
    if (this.left <= 0) return false;
    this.left--;
    return true;
  }
}

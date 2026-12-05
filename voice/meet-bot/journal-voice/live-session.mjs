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

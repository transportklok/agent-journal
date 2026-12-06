// Which Meet the bot joins and when its call opened: from MEET_URL at start, or, for a standby bot started before any call,
// from the handover file the host writes once a call opens (host/bot.sh), so the call skips the container's cold start.
import fs from 'node:fs/promises';

export const HANDOVER_FILE = '/tmp/handover.json';

/** The call the bot joins: MEET_URL and CALL_OPENED_AT when set, otherwise the handover file once the host writes it. */
export async function callToJoin(env, file = HANDOVER_FILE, pollMs = 100) {
  if (env.MEET_URL) return { meet: env.MEET_URL, openedAt: openedAt(env.CALL_OPENED_AT) };
  console.log(JSON.stringify({ standby: 'ready', at: new Date().toISOString() }));
  for (;;) {
    const text = await fs.readFile(file, 'utf8').catch(() => '');
    if (text) {
      const handed = JSON.parse(text);
      return { meet: handed.meet, openedAt: openedAt(handed.opened_at) };
    }
    await new Promise((resolve) => setTimeout(resolve, pollMs));
  }
}

/** Seconds from the call opening to a moment, to the tenth; undefined when the opening is not known. */
export function secondsSinceCall(openedAt, at) {
  return openedAt === undefined ? undefined : Math.round((at.getTime() - openedAt) / 100) / 10;
}

/** A call's opening, given in epoch seconds, as epoch milliseconds; undefined when not given. */
function openedAt(seconds) {
  const value = Number(seconds);
  return seconds && Number.isFinite(value) ? value * 1000 : undefined;
}

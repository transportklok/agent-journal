// The bot's Chrome profile keeps the Google login; what Meet stores in it besides (its service worker and caches) can serve
// a stale "you are offline" page instead of the meeting, so those are dropped before each join.
import fs from 'node:fs/promises';

export const STORED_PAGES = ['Default/Service Worker', 'Default/Cache', 'Default/Code Cache'];

/** Removes the service workers and caches from the profile, keeping its cookies and so its login. */
export async function dropStoredPages(profileDir) {
  await Promise.all(STORED_PAGES.map((folder) => fs.rm(`${profileDir}/${folder}`, { recursive: true, force: true })));
}

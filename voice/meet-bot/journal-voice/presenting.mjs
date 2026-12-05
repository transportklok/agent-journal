// Presenting a Journal tab in the Meet: a request is a file in IO_DIR, written by the model's present_journal and
// stop_presenting tools or by the host, and read by join.ts, which opens the tab and presents or stops it.
import fs from 'node:fs';

export const PRESENT_FILE = 'present.json';
export const PAGES = { home: '', tasks: 'tasks', plans: 'plans', messages: 'messages', reports: 'reports' };
// The title Chrome's --auto-select-tab-capture-source-by-title picks the tab by, so Meet presents it without a picker.
export const TAB_TITLE = 'Journal Voice presents';

/** Leaves a request to present the named Journal page, or to stop, and says what the bot answers. */
export function requestPresenting(ioDir, request) {
  if (request.page !== undefined && !(request.page in PAGES)) return `There is no Journal page called ${request.page}; it can show ${Object.keys(PAGES).join(', ')}.`;
  fs.mkdirSync(ioDir, { recursive: true });
  fs.writeFileSync(`${ioDir}/${PRESENT_FILE}.tmp`, JSON.stringify(request));
  fs.renameSync(`${ioDir}/${PRESENT_FILE}.tmp`, `${ioDir}/${PRESENT_FILE}`);
  return request.page === undefined ? 'Stopping the presentation of the Journal tab.' : `Presenting the Journal's ${request.page} page now.`;
}

/** Takes the waiting request, if any: { page } to present, or {} to stop. */
export function takeRequest(ioDir) {
  const file = `${ioDir}/${PRESENT_FILE}`;
  if (!fs.existsSync(file)) return undefined;
  const request = JSON.parse(fs.readFileSync(file, 'utf8'));
  fs.rmSync(file);
  return request;
}

/** The address of a Journal page in the viewer the bot presents. */
export const pageUrl = (base, page) => `${base.replace(/\/$/, '')}/#/${PAGES[page]}`;

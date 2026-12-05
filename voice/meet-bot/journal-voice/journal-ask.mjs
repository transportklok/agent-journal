// A question the model delegates goes to the journal through files in IO_DIR, which the host's host/questions.sh serves:
// it leaves the question for the main agent with `journal call ask` and puts the reply it gets in answers/<id>.txt.
import fs from 'node:fs';

export const NO_ANSWER = 'The journal has not answered yet. Tell the person you passed the question on and will come back to it.';

/** Leaves the question in ioDir/questions/<id>.json and resolves to ioDir/answers/<id>.txt, or NO_ANSWER after waitMs. */
export async function askJournal(ioDir, callId, question, waitMs = 120000, stepMs = 250) {
  const id = String(callId).replace(/[^\w-]/g, '_');
  fs.mkdirSync(`${ioDir}/questions`, { recursive: true });
  fs.writeFileSync(`${ioDir}/questions/${id}.tmp`, JSON.stringify({ id, question }));
  fs.renameSync(`${ioDir}/questions/${id}.tmp`, `${ioDir}/questions/${id}.json`);
  const answer = `${ioDir}/answers/${id}.txt`;
  for (let waited = 0; waited < waitMs; waited += stepMs) {
    if (fs.existsSync(answer)) return fs.readFileSync(answer, 'utf8').trim();
    await new Promise((resolve) => setTimeout(resolve, stepMs));
  }
  return NO_ANSWER;
}

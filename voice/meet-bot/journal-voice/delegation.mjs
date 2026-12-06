// What the live session is told and how it answers a tool call: the session body sent to the host exchange, and each
// delegated call answered from the journal, the Meet or the spent budget.
import { askJournal } from './journal-ask.mjs';
import { PAGES, requestPresenting } from './presenting.mjs';

export const TOOL_BUDGET_SPENT = 'No more lookups in this call. Answer from your briefing.';
export const CHECKING = 'Say in one short sentence, in the language of the meeting, that you are checking this with the journal and come back to it.';

/** The /v1/live/sessions body for the offer, with the briefing as the instructions and the three delegated tools. */
export function sessionBody(briefing, offer, model, delegateModel) {
  return {
    session: {
      model,
      instructions: briefing,
      delegation: {
        type: 'responses',
        responses: {
          model: delegateModel,
          tools: [
            { type: 'function', name: 'ask_journal', description: 'Asks the journal for a detail its briefing does not hold; never for an overview the briefing gives.', parameters: { type: 'object', properties: { question: { type: 'string' } }, required: ['question'] } },
            { type: 'function', name: 'present_journal', description: 'Presents a Journal page in the Meet when someone asks to see it.', parameters: { type: 'object', properties: { page: { type: 'string', enum: Object.keys(PAGES) } }, required: ['page'] } },
            { type: 'function', name: 'stop_presenting', description: 'Stops presenting the Journal page when someone asks.', parameters: { type: 'object', properties: {} } },
          ],
          tool_choice: 'auto',
        },
      },
    },
    transport: { type: 'webrtc', sdp: offer },
  };
}

/** Answers one function call: an ask_journal is spoken as being checked at once, then answered by the journal or its timeout. */
export async function answerToolCall(item, { ioDir, tools, send, log, waitMs }) {
  log({ event: 'tool_call', name: item.name, arguments: item.arguments });
  // Each answered call starts another delegated response; past the budget the call is answered without starting one.
  if (!tools.take()) {
    log({ event: 'tool_budget_spent', call_id: item.call_id });
    await send({ type: 'response.item.create', item: { type: 'function_call_output', call_id: item.call_id, output: TOOL_BUDGET_SPENT } });
    return;
  }
  const args = JSON.parse(item.arguments || '{}');
  if (item.name === 'ask_journal') {
    await send({ type: 'response.create', response: { instructions: CHECKING } });
    log({ event: 'tool_checking', call_id: item.call_id });
  }
  const output = item.name === 'present_journal' ? requestPresenting(ioDir, { page: args.page })
    : item.name === 'stop_presenting' ? requestPresenting(ioDir, {})
    : await askJournal(ioDir, item.call_id, args.question, waitMs);
  log({ event: 'tool_answer', call_id: item.call_id, output });
  await send({ type: 'response.item.create', item: { type: 'function_call_output', call_id: item.call_id, output } });
  await send({ type: 'response.create' });
}

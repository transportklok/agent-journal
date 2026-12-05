// A gpt-live-1.1 session over WebRTC, run by a Chrome of its own: it hears the meeting (meet_in.monitor) and speaks into
// the bot's microphone (voice_out). The API key is never here: the offer goes to IO_DIR/body.json, the host posts it with
// the key (host/exchange.sh), which adds the journal's briefing to the instructions, and puts the answer in IO_DIR/answer.sdp.
import fs from 'node:fs';
import { ToolBudget } from './live-session.mjs';
import { chromium } from 'playwright';
import { askJournal } from './journal-ask.mjs';
import { PAGES, requestPresenting } from './presenting.mjs';

const MODEL = process.env.GPT_LIVE_MODEL ?? 'gpt-live-1.1';
const briefing = fs.readFileSync(new URL('./briefing.md', import.meta.url), 'utf8');
const MAX_TOOL_CALLS = Number(process.env.GPT_LIVE_MAX_TOOL_CALLS ?? '8');
const TOOL_BUDGET_SPENT = 'No more lookups in this call. Answer from your briefing.';

/** Starts the session; resolves to { send, stop } once the answer is applied. `log` receives every event. */
export async function startGptLive(ioDir, log) {
  const browser = await chromium.launch({
    channel: 'chrome',
    headless: false,
    env: { ...process.env, PULSE_SOURCE: 'meet_in.monitor', PULSE_SINK: 'voice_out' },
    args: ['--no-sandbox', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required'],
  });
  return connect(browser, ioDir, log).catch(async (error) => {
    await browser.close().catch(() => {});
    throw error;
  });
}

/** Opens the WebRTC session in the browser's page through the host exchange; the caller closes the browser when it fails. */
async function connect(browser, ioDir, log) {
  const context = await browser.newContext();
  await context.grantPermissions(['microphone']);
  const page = await context.newPage();
  const tools = new ToolBudget(MAX_TOOL_CALLS);
  await page.route('http://localhost/**', (route) => route.fulfill({ contentType: 'text/html', body: '<audio id=out autoplay></audio>' }));
  await page.goto('http://localhost/');

  await page.exposeFunction('glEvent', async (text) => {
    const event = JSON.parse(text);
    log({ event: event.type, detail: event });
    const done = event.type === 'response.event' ? event.event : undefined;
    if (done?.type === 'response.output_item.done' && done.item?.type === 'function_call') {
      log({ event: 'tool_call', name: done.item.name, arguments: done.item.arguments });
      // Each answered call starts another delegated response; past the budget the call is answered without starting one.
      if (!tools.take()) {
        log({ event: 'tool_budget_spent', call_id: done.item.call_id });
        send({ type: 'response.item.create', item: { type: 'function_call_output', call_id: done.item.call_id, output: TOOL_BUDGET_SPENT } });
        return;
      }
      const args = JSON.parse(done.item.arguments || '{}');
      const output = done.item.name === 'present_journal' ? requestPresenting(ioDir, { page: args.page })
        : done.item.name === 'stop_presenting' ? requestPresenting(ioDir, {})
        : await askJournal(ioDir, done.item.call_id, args.question, Number(process.env.ASK_JOURNAL_SECONDS ?? '120') * 1000);
      log({ event: 'tool_answer', call_id: done.item.call_id, output });
      send({ type: 'response.item.create', item: { type: 'function_call_output', call_id: done.item.call_id, output } });
      send({ type: 'response.create' });
    }
  });
  await page.exposeFunction('glState', (state) => log({ event: `webrtc_${state}` }));

  const offer = await page.evaluate(async (duck) => {
    const pc = new RTCPeerConnection();
    window.pc = pc;
    pc.oniceconnectionstatechange = () => window.glState(pc.iceConnectionState);
    pc.ontrack = (e) => { document.getElementById('out').srcObject = e.streams[0]; };
    const mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
    pc.addTrack(mic.getAudioTracks()[0], mic);
    // With GPT_LIVE_DUCK=1, anyone speaking in the meeting while the bot talks mutes its speaker until 1.2 s of quiet;
    // by default the bot is never muted and the model handles interruptions itself.
    const audioContext = new AudioContext();
    const analyser = audioContext.createAnalyser();
    analyser.fftSize = 512;
    audioContext.createMediaStreamSource(mic).connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    let lastLoud = 0;
    let loudSince = 0;
    setInterval(() => {
      if (!duck) return;
      analyser.getFloatTimeDomainData(samples);
      const rms = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length);
      const out = document.getElementById('out');
      const now = performance.now();
      if (rms > 0.03) {
        lastLoud = now;
        loudSince = loudSince || now;
        if (!out.muted && now - loudSince > 150) { out.muted = true; window.glState('ducked'); }
      } else {
        loudSince = 0;
        if (out.muted && now - lastLoud > 700) out.muted = false;
      }
    }, 10);
    setInterval(async () => {
      const stats = await pc.getStats();
      stats.forEach((r) => {
        if (r.type === 'inbound-rtp' && r.kind === 'audio') {
          window.glState(`stats ${JSON.stringify({ lost: r.packetsLost, received: r.packetsReceived, jitter: r.jitter, jbDelayMs: r.jitterBufferEmittedCount ? Math.round((r.jitterBufferDelay / r.jitterBufferEmittedCount) * 1000) : null, concealed: r.concealedSamples, total: r.totalSamplesReceived })}`);
        }
      });
    }, 5000);
    window.dc = pc.createDataChannel('oai-events');
    window.dc.onmessage = (e) => window.glEvent(e.data);
    await pc.setLocalDescription(await pc.createOffer());
    await new Promise((resolve) => {
      if (pc.iceGatheringState === 'complete') resolve();
      pc.onicegatheringstatechange = () => pc.iceGatheringState === 'complete' && resolve();
    });
    return pc.localDescription.sdp;
  }, process.env.GPT_LIVE_DUCK === '1');

  const body = {
    session: {
      model: MODEL,
      instructions: briefing,
      delegation: {
        type: 'responses',
        responses: {
          model: process.env.GPT_LIVE_DELEGATE_MODEL ?? 'gpt-5.6-terra',
          tools: [
            { type: 'function', name: 'ask_journal', description: 'Asks the journal a question the briefing does not answer.', parameters: { type: 'object', properties: { question: { type: 'string' } }, required: ['question'] } },
            { type: 'function', name: 'present_journal', description: 'Presents a Journal page in the Meet when someone asks to see it.', parameters: { type: 'object', properties: { page: { type: 'string', enum: Object.keys(PAGES) } }, required: ['page'] } },
            { type: 'function', name: 'stop_presenting', description: 'Stops presenting the Journal page when someone asks.', parameters: { type: 'object', properties: {} } },
          ],
          tool_choice: 'auto',
        },
      },
    },
    transport: { type: 'webrtc', sdp: offer },
  };
  fs.rmSync(`${ioDir}/answer.sdp`, { force: true });
  fs.writeFileSync(`${ioDir}/body.json`, JSON.stringify(body));
  log({ event: 'offer_written' });
  for (let waited = 0; !fs.existsSync(`${ioDir}/answer.sdp`); waited += 200) {
    if (waited > 120000) throw new Error('no answer.sdp from the host exchange within 120 s');
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  const answer = fs.readFileSync(`${ioDir}/answer.sdp`, 'utf8');
  await page.evaluate((sdp) => window.pc.setRemoteDescription({ type: 'answer', sdp }), answer);

  /** Sends one client event on the data channel. */
  function send(event) {
    return page.evaluate((text) => window.dc.readyState === 'open' && window.dc.send(text), JSON.stringify(event));
  }
  /** Hangs up the peer connection, which ends the paid session at once, then closes its Chrome. */
  async function stop() {
    await page.evaluate(() => window.pc.close()).catch(() => {});
    await browser.close().catch(() => {});
  }
  return { send, stop };
}

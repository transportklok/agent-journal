import {createApp, h, nextTick} from "vue";
import {afterEach, expect, test, vi} from "vitest";
import {flush} from "./flush.js";

window.matchMedia = window.matchMedia || (() => ({matches: false, addEventListener() {}, removeEventListener() {}}));

const {api} = await import("../src/api/client.js");
const {useCheckRun} = await import("../src/composables/checkRun.js");
const {default: MemoryRound} = await import("../src/chat/MemoryRound.vue");

let app = null;

afterEach(() => {
    app?.unmount();
    app = null;
    document.body.innerHTML = "";
    vi.restoreAllMocks();
});

test("a check runs and stops through its own act, each flag up only while its act is out, and a failed act still lowers it", async () => {
    let finish = null;
    const act = vi.spyOn(api, "act").mockImplementation(() => new Promise((done) => (finish = done)));
    const {asked, run, stopping, stop} = useCheckRun(() => ({id: 7}));

    const running = run();
    expect([asked.value, stopping.value]).toEqual([true, false]);
    finish();
    await running;
    expect(asked.value).toBe(false);

    const halting = stop();
    expect([asked.value, stopping.value]).toEqual([false, true]);
    finish();
    await halting;
    expect(stopping.value).toBe(false);
    expect(act.mock.calls).toEqual([["checks", 7, "run"], ["checks", 7, "stop"]]);

    act.mockRejectedValueOnce(new Error("refused"));
    await expect(run()).rejects.toThrow("refused");
    expect(asked.value).toBe(false);
});

test("a memory round's groups open and shut on their own head", async () => {
    const host = document.body.appendChild(document.createElement("div"));
    const round = {shown: [{id: 1, weight_before: 2, weight_after: 3}], removed: [{id: 2, end_reason: "taken out"}]};
    app = createApp({render: () => h(MemoryRound, {round})});
    app.mount(host);
    await flush();
    const heads = () => [...host.querySelectorAll(".fold-head")];
    const rows = () => [...host.querySelectorAll(".memory-round-ref")].map((row) => row.textContent);

    expect(rows()).toEqual([]);
    heads()[1].click();
    await nextTick();
    expect(rows()).toEqual(["Memory 2"]);
    heads()[0].click();
    await nextTick();
    expect(rows()).toEqual(["Memory 1", "Memory 2"]);
    heads()[1].click();
    await nextTick();
    expect(rows()).toEqual(["Memory 1"]);
});

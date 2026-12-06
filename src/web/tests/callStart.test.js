import {expect, test} from "vitest";
import {nextStep, startCall} from "../src/domain/callStart.js";

const answered = {call: 7, waiting: "#/call/7", state: "ready"};
const pageUrl = (hash) => `https://journal.example/${hash}`;

test("one click opens the waiting tab at once and sends it to the call's waiting page", async () => {
    const tab = {location: {href: ""}, close: () => {}};
    const outcome = await startCall({open: () => tab, start: async () => answered, pageUrl});
    expect(tab.location.href).toBe("https://journal.example/#/call/7");
    expect(outcome).toEqual({call: answered, link: ""});
});

test("a blocked tab falls back to a link to the waiting page", async () => {
    const outcome = await startCall({open: () => null, start: async () => answered, pageUrl});
    expect(outcome.link).toBe("https://journal.example/#/call/7");
});

test("each click sends its own key and the journal's answer decides the call, so a double click is one call", async () => {
    const keys = [];
    const start = async (key) => (keys.push(key), answered);
    const [a, b] = await Promise.all([startCall({open: () => null, start, pageUrl}), startCall({open: () => null, start, pageUrl})]);
    expect(new Set(keys).size).toBe(2);
    expect(a.call.call).toBe(b.call.call);
});

test("a call that fails to start closes the tab it opened", async () => {
    let closed = false;
    const tab = {location: {href: ""}, close: () => (closed = true)};
    await expect(startCall({open: () => tab, start: async () => Promise.reject(new Error("refused")), pageUrl})).rejects.toThrow("refused");
    expect(closed).toBe(true);
});

test("the waiting page goes to the Meet only once the bot hears and speaks, and stops on a state that ends the call", () => {
    expect(nextStep({state: "joined", meeting_uri: "https://meet.google.com/a"})).toEqual({wait: true});
    expect(nextStep({state: "live", meeting_uri: "https://meet.google.com/a"})).toEqual({go: "https://meet.google.com/a"});
    expect(nextStep({state: "login_expired"})).toEqual({stop: true});
});

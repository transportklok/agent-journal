// The call button's click: the waiting tab is opened while the click still counts as the user's gesture, so a browser
// that blocks tabs opened later lets it through; when the tab is blocked anyway, the waiting page is offered as a link.

/** A key for one click, sent with the request so the journal answers a repeat of it with the same call. */
export const clickKey = () => `click-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;

/** Opens the waiting tab, starts the call and sends the tab to its waiting page; resolves to the call and, when the tab was blocked, the link to open instead. */
export async function startCall({open, start, pageUrl}) {
    const tab = open();
    try {
        const call = await start(clickKey());
        const url = pageUrl(call.waiting);
        if (!tab) return {call, link: url};
        tab.location.href = url;
        return {call, link: ""};
    } catch (error) {
        tab?.close();
        throw error;
    }
}

/** What the waiting page does with a call as the journal reads it: go to the Meet once the bot hears and speaks, stop on a state that ends the call, or keep waiting. */
export function nextStep(call) {
    if (call.state === "live" && call.meeting_uri) return {go: call.meeting_uri};
    if (["failed", "login_expired", "denied", "ended"].includes(call.state)) return {stop: true};
    return {wait: true};
}

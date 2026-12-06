<script setup>
import {onBeforeUnmount, onMounted, ref} from "vue";
import {api} from "../api/client.js";
import {nextStep} from "../domain/callStart.js";
import Spinner from "../kit/Spinner.vue";
import {route} from "../route.js";

const POLL_MS = 1000;
const call = ref(null);
const failure = ref("");
let timer = 0;

async function look() {
    try {
        call.value = await api.call(route.value.n);
    } catch (error) {
        failure.value = error.message;
        return;
    }
    const step = nextStep(call.value);
    if (step.go) return location.replace(step.go);
    if (step.wait) timer = setTimeout(look, POLL_MS);
}

onMounted(look);
onBeforeUnmount(() => clearTimeout(timer));
</script>

<template>
    <main class="call-page">
        <h1>Journal Voice</h1>
        <template v-if="failure">
            <p class="said">{{ failure }}</p>
        </template>
        <template v-else-if="call">
            <p class="said">
                <template v-if="nextStep(call).wait"><Spinner /></template>
                {{ call.said }}
            </p>
            <template v-if="call.busy">
                <p class="busy">{{ call.busy }}</p>
            </template>
            <template v-if="call.login">
                <p><a :href="call.login">Log in on the Secrets page</a></p>
            </template>
            <template v-if="call.meeting_uri && !nextStep(call).go">
                <p class="meet">The Meet: <a :href="call.meeting_uri" target="_blank" rel="noopener">{{ call.meeting_uri }}</a></p>
            </template>
        </template>
        <template v-else>
            <p class="said"><Spinner /> Starting the call…</p>
        </template>
    </main>
</template>

<style scoped>
.call-page {
    max-width: 560px;
    margin: 12vh auto;
    padding: 0 24px;
}

.said {
    display: flex;
    gap: 8px;
    align-items: center;
    font-size: 16px;
}

.busy {
    color: var(--muted);
}
</style>

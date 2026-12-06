<script setup>
import {ref} from "vue";
import {api} from "../api/client.js";
import {startCall} from "../domain/callStart.js";
import Btn from "../kit/Btn.vue";
import Icon from "../kit/Icon.vue";

const emit = defineEmits(["failed"]);
const starting = ref(false);
const link = ref("");

const pageUrl = (hash) => `${location.origin}${location.pathname}${location.search}${hash}`;

async function call() {
    if (starting.value) return;
    starting.value = true;
    link.value = "";
    try {
        const outcome = await startCall({open: () => window.open("", "_blank"), start: (key) => api.startCall(key), pageUrl});
        link.value = outcome.link;
    } catch (error) {
        emit("failed", error);
    } finally {
        starting.value = false;
    }
}
</script>

<template>
    <span class="call">
        <Btn kind="icon" :busy="starting" :disabled="starting" v-tip:call="{title: 'Call the journal', line: 'Opens a Google Meet where Journal Voice answers from the journal and asks the main agent what it does not know.'}" @click="call">
            <Icon name="phone" />
        </Btn>
        <template v-if="link">
            <a class="call-link" :href="link" target="_blank" rel="noopener" @click="link = ''">Your browser blocked the call tab: open the call</a>
        </template>
    </span>
</template>

<style scoped>
.call {
    display: inline-flex;
    align-items: center;
    gap: 6px;
}

.call-link {
    font-size: 12px;
    color: var(--accent);
}
</style>

import {ref} from "vue";
import {api} from "../api/client.js";

export function useCheckRun(check) {
    const asked = ref(false);
    const stopping = ref(false);

    function acting(flag, verb) {
        return async () => {
            flag.value = true;
            try {
                await api.act("checks", check().id, verb);
            } finally {
                flag.value = false;
            }
        };
    }

    return {asked, run: acting(asked, "run"), stopping, stop: acting(stopping, "stop")};
}

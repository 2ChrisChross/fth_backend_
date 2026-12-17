(() => {
    "use strict";
    const form = document.getElementById("mock-buyer-form");
    const list = document.getElementById("mock-buyer-list");
    const status = document.getElementById("mock-buyer-status");
    const timers = new Map();
    async function api(url, options = {}) {
        const response = await portal.api(url, options);
        if (!response.ok) throw new Error(portal.flatten(response.data) || `Request failed (${response.status}).`);
        return response.data;
    }
    function showError(error) { status.textContent = error.message || "Could not reach the server."; }
    async function refresh() {
        const buyers = await api("/api/farmers/mock-buyers/");
        list.replaceChildren();
        buyers.forEach((buyer) => {
            const row = document.createElement("p");
            row.append(document.createTextNode(`${buyer.name} (mock) `));
            const remove = document.createElement("button");
            remove.type = "button";
            remove.className = "fth-btn is-danger";
            remove.textContent = buyer.deleting ? "Retry deletion" : "Delete";
            remove.addEventListener("click", async () => {
                if (!await window.fthLook.confirm({title: `Delete the mock buyer ${buyer.name}?`, message: "Its conversations, messages, reports and images go too. It can't be undone.", confirmLabel: "Delete", cancelLabel: "Keep it", tone: "danger"})) return;
                remove.disabled = true;
                try {
                    await api(`/api/farmers/mock-buyers/${buyer.id}/`, {method: "DELETE"});
                    for (const timer of timers.get(buyer.id) || []) clearTimeout(timer);
                    timers.delete(buyer.id);
                    await window.messaging.closeMock(buyer.id);
                    await refresh();
                    status.textContent = "Mock buyer deleted.";
                } catch (error) {
                    showError(error);
                    await refresh().catch(showError);
                }
            });
            row.append(remove);
            list.append(row);
        });
    }
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        const button = form.querySelector("button");
        button.disabled = true;
        try {
            const result = await api("/api/farmers/mock-buyers/", {method: "POST", body: JSON.stringify({name: form.elements.name.value})});
            form.reset();
            await refresh();
            await window.messaging.openConversation(result.conversation);
            status.textContent = "Mock buyer created.";
        } catch (error) { showError(error); }
        finally { button.disabled = false; }
    });
    window.addEventListener("mock-message-sent", (event) => {
        const {mockId, conversationId, messageId} = event.detail;
        const pending = timers.get(mockId) || new Set();
        timers.set(mockId, pending);
        const timer = setTimeout(async () => {
            pending.delete(timer);
            try {
                await api(`/api/farmers/mock-buyers/${mockId}/replies/${messageId}/`, {method: "POST"});
                await window.messaging.refreshConversation(conversationId);
            } catch (error) { showError(error); }
        }, 10000 + Math.floor(Math.random() * 10001));
        pending.add(timer);
    });
    refresh().catch(showError);
})();

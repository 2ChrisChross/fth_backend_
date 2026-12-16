// Payout number panel (ticket 18), shared by the Farmer and Mover portals.
(() => {
    "use strict";
    const box = document.querySelector("[data-payout-number]");
    if (!box || !window.portal || !portal.hasSession()) return;
    const url = `${box.dataset.api}/payout-number/`;
    const current = box.querySelector("[data-current]");
    const pending = box.querySelector("[data-pending]");
    const form = box.querySelector("form");
    const result = form.querySelector("[data-result]");
    function show(data) {
        current.textContent = data.gcash_number || "Not set";
        pending.hidden = !data.pending_change;
        pending.textContent = data.pending_change ? `Change to ${data.pending_change.gcash_number} is waiting for Staff approval.` : "";
    }
    async function load() {
        const response = await portal.api(url);
        if (response.ok) show(response.data);
        else current.textContent = "Could not load";
    }
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        const submit = form.querySelector("button"); submit.disabled = true;
        try {
            const response = await portal.api(url, {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({gcash_number: form.elements.gcash_number.value.trim()})});
            if (!response.ok) { result.textContent = portal.flatten(response.data) || "Could not save the number."; return; }
            show(response.data); form.reset();
            result.textContent = response.data.detail || (response.data.outcome === "set" ? "Payout number saved." : "That is already your Payout number.");
        } catch (error) { result.textContent = "Could not reach the server."; }
        finally { submit.disabled = false; }
    });
    load();
})();

// The Payout number panel (tickets 18 and UI refresh 07), shared by the
// Farmer and Mover portals. It shows the current GCash number formatted
// (window.fthFormat.phone); the change form opens only when asked for.
(() => {
    "use strict";
    const box = document.querySelector("[data-payout-number]");
    if (!box || !window.portal || !portal.hasSession()) return;
    const format = window.fthFormat;
    const url = `${box.dataset.api}/payout-number/`;
    const current = box.querySelector("[data-current]");
    const pending = box.querySelector("[data-pending]");
    const change = box.querySelector("[data-change]");
    const form = box.querySelector("[data-payout-form]");
    const error = form.querySelector("[data-error]");
    const result = box.querySelector("[data-result]");
    const input = form.elements.gcash_number;

    function openForm(open, {focus = true} = {}) {
        form.hidden = !open;
        change.hidden = open;
        change.setAttribute("aria-expanded", String(open));
        error.textContent = "";
        if (open) result.textContent = "";
        else form.reset();
        const target = open ? input : change;
        if (focus && target.focus) target.focus();
    }
    function show(data) {
        current.textContent = data.gcash_number ? format.phone(data.gcash_number) : "Not set yet";
        current.classList.toggle("is-empty", !data.gcash_number);
        const label = data.gcash_number ? "Change" : "Add number";
        change.replaceChildren(window.fthLook.icon(data.gcash_number ? "pencil" : "plus"), document.createTextNode(label));
        pending.hidden = !data.pending_change;
        pending.textContent = data.pending_change ? `${format.phone(data.pending_change.gcash_number)} is waiting for Staff to approve it.` : "";
    }
    async function load() {
        const response = await portal.api(url);
        if (response.ok) show(response.data);
        else current.textContent = "Could not load your number";
    }
    change.addEventListener("click", () => openForm(true));
    box.querySelector("[data-cancel]").addEventListener("click", () => openForm(false));
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        const submit = form.querySelector("[type=submit]"); submit.disabled = true;
        try {
            const response = await portal.api(url, {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({gcash_number: input.value.trim()})});
            if (!response.ok) { error.textContent = portal.flatten(response.data) || "Could not save the number."; return; }
            show(response.data);
            openForm(false);
            result.textContent = response.data.detail || (response.data.outcome === "set" ? "Payout number saved." : "That is already your Payout number.");
        } catch (failure) { error.textContent = "Could not reach the server."; }
        finally { submit.disabled = false; }
    });
    openForm(false, {focus: false});
    load();
})();

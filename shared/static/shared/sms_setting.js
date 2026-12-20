// The SMS setting panel (capstone ticket 15), shared by the Farmer, Buyer and
// Mover portals: turn texts on or off and choose which updates are texted.
(() => {
    "use strict";
    const box = document.querySelector("[data-sms-setting]");
    if (!box || !window.portal || !portal.hasSession()) return;
    const url = `${box.dataset.api}/sms-settings/`;
    const phone = box.querySelector("[data-phone]");
    const form = box.querySelector("[data-sms-form]");
    const kinds = form.querySelector("[data-kinds]");
    const error = form.querySelector("[data-error]");
    const result = box.querySelector("[data-result]");
    const format = window.fthFormat;

    function check(name, value, label, checked) {
        const row = document.createElement("label");
        row.className = "fth-sms-check";
        const input = document.createElement("input");
        input.type = "checkbox"; input.name = name; input.value = value; input.checked = checked;
        const text = document.createElement("span"); text.textContent = label;
        row.append(input, text);
        return row;
    }
    function show(data) {
        const number = data.phone_number ? (format ? format.phone(data.phone_number) : data.phone_number) : "";
        phone.textContent = !number ? "Add a phone number to get texts."
            : data.phone_verified ? `Texts go to ${number}.` : `Texts go to ${number} once your Account is verified.`;
        form.elements.enabled.checked = data.enabled;
        kinds.querySelectorAll("label").forEach((row) => row.remove());
        for (const item of data.available_kinds) kinds.append(check("kinds", item.kind, item.label, data.kinds.includes(item.kind)));
        kinds.disabled = !data.enabled;
        form.hidden = false;
    }
    async function load() {
        const response = await portal.api(url);
        if (response.ok) show(response.data);
        else phone.textContent = "Could not load your text message setting";
    }
    form.elements.enabled.addEventListener("change", () => { kinds.disabled = !form.elements.enabled.checked; });
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        error.textContent = ""; result.textContent = "";
        const chosen = [...kinds.querySelectorAll("input:checked")].map((input) => input.value);
        const submit = form.querySelector("[type=submit]"); submit.disabled = true;
        try {
            const response = await portal.api(url, {method: "PUT", body: JSON.stringify({enabled: form.elements.enabled.checked, kinds: chosen})});
            if (!response.ok) { error.textContent = portal.flatten(response.data) || "Could not save the setting."; return; }
            show(response.data);
            result.textContent = response.data.enabled ? "Saved. You will get texts." : "Saved. Texts are off.";
        } catch (failure) { error.textContent = "Could not reach the server."; }
        finally { submit.disabled = false; }
    });
    load();
})();

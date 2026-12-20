// The "Add your map pin" banner (capstone ticket 48), shared by the Farmer,
// Buyer and Mover portals (markup: shared/map_pin.html). It shows only while
// one of the Account's Farms, its Business or its company address waits for
// a map pin (GET <api>/map-pins/ "needed"), says what waits for it, and adds
// the pin (POST <api>/map-pins/). The server checks the pin is in the
// address's own barangay.
(() => {
    "use strict";
    const box = document.querySelector("[data-map-pin]");
    if (!box || !window.portal || !portal.hasSession()) return;
    const url = `${box.dataset.api}/map-pins/`;
    const text = box.querySelector("[data-map-pin-text]");
    const open = box.querySelector("[data-map-pin-open]");
    const form = box.querySelector("[data-map-pin-form]");
    const choice = box.querySelector("[data-map-pin-address]");
    const error = form.querySelector("[data-error]");
    const result = box.querySelector("[data-result]");
    const input = form.elements.gps_coordinates;

    function sentence(item) {
        return `${item.label} has no map pin yet, so ${item.needed_for} waits for it.`;
    }
    function show(data) {
        const needed = (data && data.needed) || [];
        box.hidden = needed.length === 0;
        text.textContent = `${needed.map(sentence).join(" ")} Add it when your signal is better.`;
        choice.replaceChildren(...needed.map((item) => {
            const option = document.createElement("option");
            option.value = String(item.address_id);
            option.textContent = item.label;
            return option;
        }));
        choice.closest(".fth-field").hidden = needed.length < 2;
    }
    function openForm(shown) {
        form.hidden = !shown;
        open.hidden = shown;
        open.setAttribute("aria-expanded", String(shown));
        error.textContent = "";
        if (shown && input.focus) input.focus();
    }
    async function load() {
        const response = await portal.api(url);
        if (response.ok) show(response.data);
    }

    open.addEventListener("click", () => openForm(true));
    box.querySelector("[data-cancel]").addEventListener("click", () => openForm(false));
    // Where the phone is now, for someone standing at the place.
    box.querySelector("[data-locate]").addEventListener("click", () => {
        if (!window.navigator || !navigator.geolocation) {
            error.textContent = "This browser can't tell where you are. Type the coordinates instead.";
            return;
        }
        navigator.geolocation.getCurrentPosition(
            (position) => { input.value = `${position.coords.latitude.toFixed(7)}, ${position.coords.longitude.toFixed(7)}`; },
            () => { error.textContent = "Your location could not be read. Type the coordinates instead."; },
        );
    });
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        error.textContent = "";
        const pin = input.value.trim();
        if (!pin) { error.textContent = "Enter the latitude and longitude, like 15.75999, 121.56087."; return; }
        const submit = form.querySelector("[type=submit]");
        submit.disabled = true;
        try {
            const response = await portal.api(url, {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({address_id: Number(choice.value), gps_coordinates: pin}),
            });
            if (!response.ok) {
                const data = response.data || {};
                error.textContent = (data.gps_coordinates || [])[0] || portal.flatten(data) || "The pin could not be saved.";
                return;
            }
            input.value = "";
            openForm(false);
            show(response.data);
            result.textContent = "Map pin added.";
        } catch (failure) {
            error.textContent = "Could not reach the server.";
        } finally {
            submit.disabled = false;
        }
    });
    openForm(false);
    load();
    window.fthMapPin = {load};
})();

// Registering without a map pin (capstone ticket 48): window.fthPinSkip.
//
// A registration address whose _pin.html has `skip` set gets a "Can't use
// the map?" link that opens the skip panel at any time, and the panel opens
// by itself when the map errors or has not loaded within WAIT_MS. Ticking
// "Register without a map pin for now" sends `no_pin: true` for that
// address; the province, town and barangay are still needed.
//
//   fthPinSkip.WAIT_MS                     10000
//   fthPinSkip.shouldOffer(state, ms)      state is the picker's
//                                          data-map: "loaded", "failed" or
//                                          missing (still loading)
//   fthPinSkip.pinFields(gps, ticked)      {gps_coordinates, no_pin}: a
//                                          confirmed pin always wins
//   fthPinSkip.skipped(form, prefix)       the address's box is ticked
//   fthPinSkip.watch(picker)               wires one picker (done for every
//                                          picker with a skip panel on load)
//
// dashboard/region3_picker.js sets data-map and fires "region3-map".
(() => {
    "use strict";
    const WAIT_MS = 10000;
    const FAILED = "The map could not load.";
    const SLOW = "The map is taking long to load.";

    function shouldOffer(state, elapsed) {
        return state === "failed" || (state !== "loaded" && elapsed >= WAIT_MS);
    }

    function pinFields(gps, ticked) {
        const pin = String(gps || "").trim();
        if (pin) return {gps_coordinates: pin, no_pin: false};
        return {gps_coordinates: "", no_pin: Boolean(ticked)};
    }

    function skipped(form, prefix) {
        const box = form.elements[`${prefix}no_pin`];
        return Boolean(box && box.checked);
    }

    function watch(picker) {
        const panel = picker.querySelector("[data-pin-skip]");
        const open = picker.querySelector("[data-pin-skip-open]");
        const reason = picker.querySelector("[data-pin-skip-reason]");
        if (!panel || !open) return;
        const state = () => picker.dataset.map || "loading";
        function show(why) {
            panel.hidden = false;
            open.setAttribute("aria-expanded", "true");
            if (reason && why) reason.textContent = why;
        }
        open.addEventListener("click", () => show(""));
        // Ticking the box answers "Place the pin on the map".
        const box = picker.querySelector("[data-no-pin]");
        const error = picker.querySelector(`[data-error-for="${picker.dataset.prefix}gps_coordinates"]`);
        if (box) box.addEventListener("change", () => { if (box.checked && error) error.textContent = ""; });
        picker.addEventListener("region3-map", () => {
            if (shouldOffer(state(), 0)) show(FAILED);
        });
        if (state() === "failed") show(FAILED);
        setTimeout(() => {
            if (shouldOffer(state(), WAIT_MS)) show(state() === "failed" ? FAILED : SLOW);
        }, WAIT_MS);
    }

    window.fthPinSkip = {WAIT_MS, shouldOffer, pinFields, skipped, watch};
    document.querySelectorAll(".region3-picker").forEach(watch);
})();

// The Rate Card's edit and add forms (UI refresh ticket 14): as Staff type,
// the example fee and the confirmation say what an Order of the example
// distance would cost in the band (base fee + per-km rate x km), so the
// dialog that asks before saving shows the fee (dashboard/staff.js asks).
(() => {
    "use strict";

    function exampleFee(base, perKm, km) {
        const fee = Number(base) + Number(perKm) * Number(km);
        return Number.isFinite(fee) ? Math.round(fee * 100) / 100 : null;
    }

    function update(form, format) {
        const value = (selector) => form.querySelector(selector).value.trim();
        const km = form.dataset.exampleKm;
        const kmText = `${Number(km)} km`;
        const weight = value("[data-weight]");
        const base = value("[data-base]");
        const perKm = value("[data-per-km]");
        const note = form.querySelector("[data-example]");
        const button = form.querySelector("button[data-confirm]");
        const fee = base !== "" && perKm !== "" ? exampleFee(base, perKm, km) : null;
        const after = "New quotes and Orders not yet accepted use it.";
        if (fee === null) {
            note.textContent = `Fill in the band to see what a ${kmText} Order would cost.`;
            button.dataset.confirmMessage = after;
        } else {
            note.textContent = `A ${kmText} Order costs ${format.money(fee)}.`;
            button.dataset.confirmMessage = `A ${kmText} Order would cost ${format.money(fee)}. ${after}`;
        }
        if (weight !== "" && Number(weight) > 0) {
            const verb = form.hasAttribute("data-new") ? "Add a band" : "Save the band";
            button.dataset.confirm = `${verb} up to ${format.weight(weight)}?`;
        }
    }

    function init(document, format) {
        document.querySelectorAll("form[data-rate-band]").forEach((form) => {
            form.addEventListener("input", () => update(form, format));
        });
    }

    window.fthRateCard = {exampleFee, update};
    if (typeof document !== "undefined" && window.fthFormat) {
        const start = () => init(document, window.fthFormat);
        if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
        else start();
    }
})();

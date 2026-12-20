// Mover registration: the four steps come from shared/registration.js; this
// file sends the registration (upload slots, direct uploads, then
// /api/movers/v2/register/ with the Mover and its first Vehicle).
(() => {
    "use strict";
    const API = "/api/movers";
    const form = document.getElementById("movers-register");
    const fields = ["street_address", "barangay", "municipality_city", "province", "postal_code", "country", "gps_coordinates"];
    const value = (name) => form.elements[name].value.trim();
    // The pin, or no_pin when the address is registered without one (ticket 48).
    const address = (prefix) => {
        const values = Object.fromEntries(fields.map((field) => [field, value(`${prefix}${field}`)]));
        return Object.assign(values, fthPinSkip.pinFields(values.gps_coordinates, fthPinSkip.skipped(form, prefix)));
    };
    const postJson = async (url, body) => {
        const response = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
        let data = {};
        try { data = await response.json(); } catch (error) { data = {}; }
        return {ok: response.ok, data};
    };

    async function submit(ui) {
        const inputs = [...form.querySelectorAll("[data-doc-type]")];
        ui.status("Preparing your documents…");
        const slots = await postJson(`${API}/v2/register/upload-urls/`, {
            files: inputs.map((input) => ({doc_type: input.dataset.docType, content_type: input.files[0].type, size: input.files[0].size})),
        });
        if (!slots.ok) throw fthRegister.serverError(slots.data, "Could not prepare the uploads.");
        for (let i = 0; i < inputs.length; i++) {
            ui.status(`Uploading document ${i + 1} of ${inputs.length}…`);
            const sent = await fetch(slots.data.uploads[i].upload_url, {method: "PUT", headers: slots.data.uploads[i].upload_headers, body: inputs[i].files[0]});
            if (!sent.ok) throw new Error("A document upload failed. Try again.");
        }
        const body = Object.fromEntries(["username", "first_name", "middle_name", "last_name", "date_of_birth", "phone_number", "company_name", "company_phone", "company_email"].map((name) => [name, value(name)]));
        Object.assign(body, {
            password: form.elements.password.value,
            password_confirm: form.elements.password_confirm.value,
            role: "Mover_Manager",
            personal_address: address("personal_"),
            company_address: address("company_"),
            vehicle: {
                model: value("vehicle_model"),
                plate_number: value("vehicle_plate_number"),
                max_weight_capacity_kg: value("vehicle_max_weight_capacity_kg"),
                max_volume_capacity_m3: value("vehicle_max_volume_capacity_m3"),
                body_type: value("vehicle_body_type"),
                is_refrigerated: form.elements.vehicle_is_refrigerated.checked,
            },
            uploads: slots.data.uploads.map((slot) => slot.upload_token),
        });
        ui.status("Creating your Account…");
        const submitted = await postJson(`${API}/v2/register/`, body);
        if (!submitted.ok) throw fthRegister.serverError(submitted.data, "Registration failed.");
        location.href = "/users/frontend_access/movers/login/?registered=1";
    }

    fthRegister.start(form, {aliases: {files: "uploads", documents: "uploads"}, submit});
})();

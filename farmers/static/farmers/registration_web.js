// Farmer registration: the four steps come from shared/registration.js; this
// file checks the farm size and sends the registration (address check, upload
// slots, direct uploads, then /api/farmers/v2/register/).
(() => {
    "use strict";

    const form = document.getElementById("registration-form");
    const root = document.querySelector("[data-region3-root]");
    const fields = ["street_address", "postal_code", "country", "province", "municipality_city", "barangay", "gps_coordinates"];
    // The Farmer API's names for the form's fields.
    const ALIASES = {
        phonenumber: "phone_number",
        firstname: "first_name",
        lastname: "last_name",
        middle_name: "middle_name",
        province: "personal_province",
        municipality: "personal_municipality_city",
        baranggay: "personal_barangay",
        house_number: "personal_house_number",
        street: "personal_street_address",
        postal_code: "personal_postal_code",
        farm_municipality: "farm_municipality_city",
        farm_street: "farm_street_address",
        files: "uploads",
        documents: "uploads",
    };

    const value = (name) => ((form.elements[name] || {}).value || "").trim();
    // The pin, or no_pin when the address is registered without one (ticket 48).
    function address(prefix) {
        const values = {};
        fields.forEach((name) => { values[name] = value(`${prefix}${name}`); });
        return Object.assign(values, fthPinSkip.pinFields(values.gps_coordinates, fthPinSkip.skipped(form, prefix)));
    }

    async function postJson(url, body) {
        const response = await fetch(url, {
            method: "POST",
            credentials: "same-origin",
            headers: {"Content-Type": "application/json", "X-CSRFToken": form.elements.csrfmiddlewaretoken.value},
            body: JSON.stringify(body),
        });
        let data = {};
        try { data = await response.json(); } catch (error) { data = {}; }
        return {ok: response.ok, data};
    }

    const SQUARE_METERS = {hectare: 10000, square_meter: 1, square_yard: 0.83612736};
    const UNIT_NAMES = {hectare: "hectares", square_meter: "square meters", square_yard: "square yards"};
    const sizeHint = form.querySelector("[data-size-hint]");
    function hectares() {
        return (Number(form.elements.farm_size.value) * SQUARE_METERS[form.elements.farm_size_unit.value]) / 10000;
    }
    function checkSize() {
        const unit = form.elements.farm_size_unit.value;
        const limit = (ha) => (ha * 10000 / SQUARE_METERS[unit]).toLocaleString("en-US", {maximumFractionDigits: 2});
        const range = `From ${limit(0.1)} to ${limit(1000)} ${UNIT_NAMES[unit]}.`;
        const raw = form.elements.farm_size.value;
        let problem = "";
        if (raw !== "") {
            const ha = Math.round(hectares() * 100) / 100;
            if (!Number.isFinite(ha) || ha < 0.1 || ha > 1000) problem = `The farm size must be ${range.charAt(0).toLowerCase()}${range.slice(1)}`;
        }
        form.elements.farm_size.setCustomValidity(problem);
        sizeHint.textContent = raw !== "" && !problem && unit !== "hectare" ? `${range} That is about ${hectares().toFixed(2)} hectares.` : range;
    }
    form.elements.farm_size.addEventListener("input", checkSize);
    form.elements.farm_size_unit.addEventListener("change", checkSize);
    checkSize();

    const documentInputs = () => Array.from(form.querySelectorAll("input[type=file][data-doc-type]"));

    async function submit(ui) {
        ui.status("Checking your addresses…");
        const personal = address("personal_");
        const farm = address("farm_");
        const check = await postJson(root.dataset.addressCheckUrl, {personal_address: personal, farm_address: farm});
        if (!check.ok) throw fthRegister.serverError(check.data);

        ui.status("Preparing your documents…");
        const inputs = documentInputs();
        const slots = await postJson(root.dataset.uploadUrlsUrl, {
            files: inputs.map((input) => ({
                doc_type: input.dataset.docType,
                content_type: input.files[0].type,
                size: input.files[0].size,
            })),
        });
        if (!slots.ok) throw fthRegister.serverError(slots.data, "Could not prepare the uploads.");

        for (let i = 0; i < inputs.length; i += 1) {
            ui.status(`Uploading document ${i + 1} of ${inputs.length}…`);
            const slot = slots.data.uploads[i];
            const upload = await fetch(slot.upload_url, {method: "PUT", headers: slot.upload_headers, body: inputs[i].files[0]});
            if (!upload.ok) throw new Error(`Document ${i + 1} could not be uploaded. Try again.`);
        }

        ui.status("Creating your Account…");
        const registration = await postJson(root.dataset.registerUrl, {
            username: value("username"),
            phonenumber: value("phone_number"),
            password: form.elements.password.value,
            password_confirm: form.elements.password_confirm.value,
            firstname: value("first_name"),
            middle_name: value("middle_name"),
            lastname: value("last_name"),
            region: "Region III",
            province: personal.province,
            municipality: personal.municipality_city,
            baranggay: personal.barangay,
            house_number: value("personal_house_number"),
            street: personal.street_address,
            postal_code: personal.postal_code,
            country: personal.country,
            personal_gps_coordinates: personal.gps_coordinates,
            personal_no_pin: personal.no_pin,
            farm_size: value("farm_size"),
            farm_size_unit: value("farm_size_unit"),
            farm_region: "Region III",
            farm_province: farm.province,
            farm_municipality: farm.municipality_city,
            farm_barangay: farm.barangay,
            farm_house_number: value("farm_house_number"),
            farm_street: farm.street_address,
            farm_postal_code: farm.postal_code,
            farm_country: farm.country,
            farm_gps_coordinates: farm.gps_coordinates,
            farm_no_pin: farm.no_pin,
            uploads: slots.data.uploads.map((slot) => slot.upload_token),
        });
        if (!registration.ok) throw fthRegister.serverError(registration.data, "Registration failed.");
        location.href = `${root.dataset.loginUrl}?registered=1`;
    }

    fthRegister.start(form, {aliases: ALIASES, submit});
})();

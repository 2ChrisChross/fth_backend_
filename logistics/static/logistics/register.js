(() => {
    "use strict";
    // Same flow as businesses/register.js: upload slots, direct PUT to R2,
    // then submit the upload tokens with the registration.
    const API = "/api/logistics";
    const form = document.getElementById("logistics-register");
    const root = document.querySelector("[data-region3-root]");
    const result = document.getElementById("result");
    const inputs = [...form.querySelectorAll("[data-doc-type]")];
    const fields = ["street_address", "barangay", "municipality_city", "province", "postal_code", "country", "gps_coordinates"];
    const value = (name) => form.elements[name].value.trim();
    const address = (prefix) => Object.fromEntries(fields.map((field) => [field, value(`${prefix}${field}`)]));
    const flatten = (data) => typeof data === "object" && data !== null ? Object.values(data).map(flatten).join(" ") : String(data || "");
    let postalPromise;
    document.querySelectorAll(".region3-picker").forEach((picker) => {
        let latest = 0;
        picker.addEventListener("region3-locality", async ({detail}) => {
            const current = ++latest;
            try {
                if (!postalPromise) postalPromise = fetch(root.dataset.postalUrl).then((response) => {
                    if (!response.ok) throw new Error("Postal codes unavailable.");
                    return response.json();
                });
                const data = await postalPromise;
                if (current !== latest) return;
                const postal = form.elements[`${picker.dataset.prefix}postal_code`];
                postal.value = data.zips[detail.code] || "";
                postal.readOnly = Boolean(postal.value);
            } catch (error) {
                postalPromise = null;
                result.textContent = "Postal code lookup failed. Enter the postal code manually.";
            }
        });
    });
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        if (form.elements.password.value !== form.elements.password_confirm.value) {
            result.textContent = "Passwords do not match.";
            return;
        }
        if (!value("personal_gps_coordinates") || !value("company_gps_coordinates")) {
            result.textContent = "Confirm the map pin for both addresses.";
            return;
        }
        for (const input of inputs) {
            const file = input.files[0];
            if (!file || !input.accept.split(",").includes(file.type) || file.size > 10 * 1024 * 1024) {
                result.textContent = `Provide all ${inputs.length} documents as JPG, PNG or PDF files, each no larger than 10 MB.`;
                return;
            }
        }
        const button = form.querySelector("[type=submit]");
        button.disabled = true;
        try {
            result.textContent = "Preparing document uploads...";
            const response = await fetch(`${API}/v2/register/upload-urls/`, {
                method: "POST", headers: {"Content-Type": "application/json"},
                body: JSON.stringify({files: inputs.map((input) => ({doc_type: input.dataset.docType, content_type: input.files[0].type, size: input.files[0].size}))}),
            });
            const slots = await response.json();
            if (!response.ok) throw new Error(flatten(slots));
            for (let i = 0; i < inputs.length; i++) {
                result.textContent = `Uploading document ${i + 1} of ${inputs.length}...`;
                const sent = await fetch(slots.uploads[i].upload_url, {method: "PUT", headers: slots.uploads[i].upload_headers, body: inputs[i].files[0]});
                if (!sent.ok) throw new Error("A document upload failed. Try again.");
            }
            const body = Object.fromEntries(["username", "first_name", "middle_name", "last_name", "date_of_birth", "phone_number", "company_name", "company_phone", "company_email"].map((name) => [name, value(name)]));
            Object.assign(body, {
                password: form.elements.password.value,
                password_confirm: form.elements.password_confirm.value,
                role: "Logistics_Manager",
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
                uploads: slots.uploads.map((slot) => slot.upload_token),
            });
            result.textContent = "Submitting registration...";
            const submitted = await fetch(`${API}/v2/register/`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
            const data = await submitted.json();
            if (!submitted.ok) throw new Error(flatten(data));
            location.href = "/users/frontend_access/logistics/login/?registered=1";
        } catch (error) {
            result.textContent = error.message || "Could not reach the server.";
        } finally {
            button.disabled = false;
        }
    });
})();

(() => {
    "use strict";
    const form = document.getElementById("buyer-register");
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
        if (!value("personal_gps_coordinates") || !value("business_gps_coordinates")) {
            result.textContent = "Confirm the map pin for both addresses.";
            return;
        }
        for (const input of inputs) {
            const file = input.files[0];
            if (!file || !input.accept.split(",").includes(file.type) || file.size > 10 * 1024 * 1024) {
                result.textContent = "Provide four JPG, PNG or PDF files, each no larger than 10 MB.";
                return;
            }
        }
        const button = form.querySelector("[type=submit]");
        button.disabled = true;
        try {
            result.textContent = "Preparing document uploads...";
            const response = await fetch("/api/businesses/v2/register/upload-urls/", {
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
            const body = Object.fromEntries(["username", "first_name", "middle_name", "last_name", "date_of_birth", "phone_number", "business_name"].map((name) => [name, value(name)]));
            Object.assign(body, {password: form.elements.password.value, password_confirm: form.elements.password_confirm.value, role: "Bulk_Buyer", personal_address: address("personal_"), business_address: address("business_"), uploads: slots.uploads.map((slot) => slot.upload_token)});
            result.textContent = "Submitting registration...";
            const submitted = await fetch("/api/businesses/v2/register/", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
            const data = await submitted.json();
            if (!submitted.ok) throw new Error(flatten(data));
            location.href = "/users/frontend_access/businesses/login/?registered=1";
        } catch (error) {
            result.textContent = error.message || "Could not reach the server.";
        } finally {
            button.disabled = false;
        }
    });
})();

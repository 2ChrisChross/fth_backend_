(() => {
    "use strict";

    const form = document.getElementById("registration-form");
    const result = document.getElementById("form-result");
    const button = document.getElementById("submit-button");
    const root = document.querySelector("[data-region3-root]");
    const fields = ["street_address", "postal_code", "country", "province", "municipality_city", "barangay", "gps_coordinates"];
    const MAX_BYTES = 10 * 1024 * 1024;

    function value(name) {
        return ((form.elements[name] || {}).value || "").trim();
    }

    function address(prefix) {
        const values = {};
        fields.forEach((name) => {
            values[name] = value(`${prefix}${name}`);
        });
        return values;
    }

    function show(message, ok) {
        result.textContent = message;
        result.className = `form-result ${ok ? "ok" : "error"}`;
    }

    function flatten(data) {
        if (typeof data === "string") return data;
        if (Array.isArray(data)) return data.map(flatten).join(" ");
        if (data && typeof data === "object") {
            return Object.entries(data).map(([name, errors]) => `${name}: ${flatten(errors)}`).join(" ");
        }
        return String(data);
    }

    async function postJson(url, body) {
        const response = await fetch(url, {
            method: "POST",
            credentials: "same-origin",
            headers: {"Content-Type": "application/json", "X-CSRFToken": form.elements.csrfmiddlewaretoken.value},
            body: JSON.stringify(body),
        });
        let data = {};
        try {
            data = await response.json();
        } catch (error) {
            data = {};
        }
        return {ok: response.ok, data};
    }

    function documentInputs() {
        return Array.from(form.querySelectorAll("input[type=file][data-doc-type]"));
    }

    function checkFiles() {
        for (const input of documentInputs()) {
            const file = input.files[0];
            if (!file) return "Attach all five documents, including the profile photo.";
            const allowed = input.accept.split(",");
            if (!allowed.includes(file.type)) return `${file.name}: this file type is not accepted for ${input.closest("label").querySelector("strong").textContent}.`;
            if (file.size > MAX_BYTES) return `${file.name}: files must be 10 MB or smaller.`;
        }
        return "";
    }

    documentInputs().forEach((input) => {
        input.addEventListener("change", () => {
            const box = input.closest("label");
            const label = box.querySelector("[data-file-name]");
            const preview = box.querySelector("[data-preview]");
            const file = input.files[0];
            if (preview.src) URL.revokeObjectURL(preview.src);
            preview.removeAttribute("src");
            preview.hidden = true;
            if (!file) {
                label.textContent = label.dataset.original;
                return;
            }
            label.textContent = file.name;
            if (file.type.startsWith("image/")) {
                preview.src = URL.createObjectURL(file);
                preview.alt = file.name;
                preview.hidden = false;
            }
        });
        const label = input.closest("label").querySelector("[data-file-name]");
        label.dataset.original = label.textContent;
    });

    document.querySelectorAll("[data-toggle-password]").forEach((toggle) => {
        toggle.addEventListener("click", () => {
            const input = toggle.parentElement.querySelector("input");
            const show = input.type === "password";
            input.type = show ? "text" : "password";
            toggle.textContent = show ? "Hide" : "Show";
            toggle.setAttribute("aria-pressed", String(show));
        });
    });

    const matchHint = form.querySelector("[data-password-match]");
    function checkPasswordMatch() {
        const confirm = form.elements.password_confirm.value;
        const same = form.elements.password.value === confirm;
        form.elements.password_confirm.setCustomValidity(same ? "" : "The passwords do not match.");
        matchHint.textContent = confirm ? (same ? "Passwords match." : "The passwords do not match.") : "";
        matchHint.className = `field-hint ${confirm ? (same ? "ok" : "error") : ""}`;
        return same;
    }
    form.elements.password.addEventListener("input", checkPasswordMatch);
    form.elements.password_confirm.addEventListener("input", checkPasswordMatch);

    const SQUARE_METERS = {hectare: 10000, square_meter: 1, square_yard: 0.83612736};
    const UNIT_NAMES = {hectare: "hectares", square_meter: "square meters", square_yard: "square yards"};
    const sizeHint = form.querySelector("[data-size-hint]");
    function hectares() {
        const amount = Number(form.elements.farm_size.value);
        return (amount * SQUARE_METERS[form.elements.farm_size_unit.value]) / 10000;
    }
    function checkSize() {
        const unit = form.elements.farm_size_unit.value;
        const limit = (ha) => (ha * 10000 / SQUARE_METERS[unit]).toLocaleString("en-US", {maximumFractionDigits: 2});
        const text = `Allowed: ${limit(0.1)} to ${limit(1000)} ${UNIT_NAMES[unit]}.`;
        const raw = form.elements.farm_size.value;
        let problem = "";
        if (raw !== "") {
            const ha = Math.round(hectares() * 100) / 100;
            if (!Number.isFinite(ha) || ha < 0.1 || ha > 1000) problem = text;
        }
        form.elements.farm_size.setCustomValidity(problem);
        sizeHint.textContent = problem || (raw !== "" ? `${text} About ${hectares().toFixed(2)} hectares.` : text);
        sizeHint.className = `field-hint ${problem ? "error" : ""}`;
    }
    form.elements.farm_size.addEventListener("input", checkSize);
    form.elements.farm_size_unit.addEventListener("change", checkSize);
    checkSize();

    let postalPromise = null;
    function loadPostalCodes() {
        if (!postalPromise) {
            postalPromise = fetch(root.dataset.postalUrl)
                .then((response) => (response.ok ? response.json() : {zips: {}}))
                .then((data) => data.zips || {})
                .catch(() => {
                    postalPromise = null;
                    return {};
                });
        }
        return postalPromise;
    }
    document.querySelectorAll(".region3-picker").forEach((picker) => {
        const prefix = picker.dataset.prefix;
        let latest = 0;
        picker.addEventListener("region3-locality", async (event) => {
            const ticket = ++latest;
            const postal = form.elements[`${prefix}postal_code`];
            const {city, code} = event.detail;
            const zips = await loadPostalCodes();
            if (ticket !== latest) return;
            const zip = code ? zips[code] || "" : "";
            postal.value = zip || "";
            postal.readOnly = Boolean(zip);
            postal.placeholder = zip || (city ? "Enter the 4-digit postal code" : "Set from the map or city");
        });
    });

    function pinProblem() {
        const missing = [];
        if (!value("personal_gps_coordinates")) missing.push("your residence");
        if (!value("farm_gps_coordinates")) missing.push("your farm");
        if (!missing.length) return "";
        return `You have not clicked "Confirm pin" for ${missing.join(" and ")} yet. Place the pin on the map and click "Confirm pin" to save the GPS coordinates.`;
    }

    async function submit() {
        const pinError = pinProblem();
        if (pinError) return show(pinError, false);
        const fileError = checkFiles();
        if (fileError) return show(fileError, false);

        show("Checking addresses...", true);
        const personal = address("personal_");
        const farm = address("farm_");
        const check = await postJson(root.dataset.addressCheckUrl, {personal_address: personal, farm_address: farm});
        if (!check.ok) {
            const messages = Object.entries(check.data).map(([name, errors]) => {
                const label = name === "personal_address" ? "Residence" : name === "farm_address" ? "Farm" : name;
                return `${label}: ${flatten(errors)}`;
            });
            return show(messages.join(" "), false);
        }

        show("Preparing uploads...", true);
        const inputs = documentInputs();
        const slots = await postJson(root.dataset.uploadUrlsUrl, {
            files: inputs.map((input) => ({
                doc_type: input.dataset.docType,
                content_type: input.files[0].type,
                size: input.files[0].size,
            })),
        });
        if (!slots.ok) return show(flatten(slots.data) || "Could not prepare the uploads.", false);

        for (let i = 0; i < inputs.length; i += 1) {
            show(`Uploading document ${i + 1} of ${inputs.length}...`, true);
            const slot = slots.data.uploads[i];
            const upload = await fetch(slot.upload_url, {
                method: "PUT",
                headers: slot.upload_headers,
                body: inputs[i].files[0],
            });
            if (!upload.ok) return show(`Document ${i + 1} could not be uploaded. Try again.`, false);
        }

        show("Creating your account...", true);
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
            uploads: slots.data.uploads.map((slot) => slot.upload_token),
        });
        if (!registration.ok) return show(flatten(registration.data) || "Registration failed.", false);
        form.reset();
        documentInputs().forEach((input) => input.dispatchEvent(new Event("change")));
        checkPasswordMatch();
        checkSize();
        show("Registration submitted. Redirecting to sign in...", true);
        location.href = `${root.dataset.loginUrl}?registered=1`;
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        button.disabled = true;
        try {
            await submit();
        } catch (error) {
            show("Something went wrong reaching the server. Try again.", false);
        } finally {
            button.disabled = false;
        }
    });
})();

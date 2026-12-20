// The step-by-step registration shared by the Farmer, Buyer and Mover portals
// (UI refresh ticket 16): window.fthRegister.
//
//   fthRegister.fieldErrors(data, aliases)  a server error body as
//                              {inputName: "message"}; "" holds what belongs
//                              to no field
//   fthRegister.passwordRules(password)     [{key, label, met}]
//   fthRegister.start(form, {aliases, submit})
//                              runs the four steps of
//                              shared/registration/base.html; `submit(ui)` is
//                              the portal's own sending (same data, same
//                              endpoints as before) and may throw
//                              fthRegister.serverError(body) to show a
//                              server's answer next to its fields
//
// How to use it is in docs/ARCHITECTURE.md §14 "Sign-in and registration".
(() => {
    "use strict";
    const MAX_BYTES = 10 * 1024 * 1024;
    const FORM_WIDE = new Set(["detail", "non_field_errors"]);

    // All the messages in one server value, as one line.
    function messages(value) {
        if (value === null || value === undefined) return "";
        if (typeof value === "string") return value;
        if (Array.isArray(value)) return value.map(messages).filter(Boolean).join(" ");
        if (typeof value === "object") return Object.values(value).map(messages).filter(Boolean).join(" ");
        return String(value);
    }

    // Where each server error goes. A nested object (an address, the Vehicle)
    // goes to "<prefix>_<field>", where personal_address.street_address is
    // the input personal_street_address. An error about a whole address goes
    // to its map pin. `aliases` renames API fields to the form's names.
    function fieldErrors(data, aliases = {}) {
        const out = {};
        const put = (name, message) => {
            if (!message) return;
            out[name] = out[name] ? `${out[name]} ${message}` : message;
        };
        if (data === null || data === undefined) return out;
        if (typeof data !== "object" || Array.isArray(data)) {
            put("", messages(data));
            return out;
        }
        Object.entries(data).forEach(([key, value]) => {
            if (FORM_WIDE.has(key)) return put("", messages(value));
            if (Object.hasOwn(aliases, key)) return put(aliases[key], messages(value));
            if (value && typeof value === "object" && !Array.isArray(value)) {
                const prefix = key.replace(/_address$/, "");
                Object.entries(value).forEach(([field, inner]) => {
                    const name = `${prefix}_${field}`;
                    put(Object.hasOwn(aliases, name) ? aliases[name] : name, messages(inner));
                });
                return undefined;
            }
            if (/_address$/.test(key)) return put(key.replace(/_address$/, "_gps_coordinates"), messages(value));
            return put(key, messages(value));
        });
        return out;
    }

    // The rules a browser can check. The server also refuses common
    // passwords, which the page states without a tick.
    function passwordRules(password) {
        const value = String(password || "");
        return [
            {key: "length", label: "At least 8 characters", met: value.length >= 8},
            {key: "letters", label: "Not only numbers", met: /\D/.test(value)},
        ];
    }

    class ServerError extends Error {
        constructor(data, fallback) {
            super(fallback || "The registration was not accepted.");
            this.data = data;
        }
    }
    const serverError = (data, fallback) => new ServerError(data, fallback);

    function start(form, {aliases = {}, submit}) {
        const root = form.closest("[data-region3-root]") || document.querySelector("[data-region3-root]");
        const steps = [...form.querySelectorAll("[data-step]")];
        const back = form.querySelector("[data-step-back]");
        const next = form.querySelector("[data-step-next]");
        const send = form.querySelector("[data-step-submit]");
        const result = form.querySelector("[data-form-result]");
        const progress = document.querySelector("[data-progress]");
        let current = 0;

        function status(message, tone = "") {
            result.textContent = message;
            result.className = `fth-reg-result${tone ? ` is-${tone}` : ""}`;
        }

        // Every named field gets an error line under it, read out with it.
        function slot(name) {
            let line = form.querySelector(`[data-error-for="${name}"]`);
            if (line) return line;
            const input = form.elements[name];
            if (!input || !input.closest) return null;
            const host = input.closest(".fth-field, .fth-doc") || input.parentElement;
            line = document.createElement("span");
            line.className = "fth-error";
            line.dataset.errorFor = name;
            host.append(line);
            return line;
        }
        function link(name, line) {
            const input = form.elements[name];
            if (!input || !input.setAttribute || !line) return;
            if (!line.id) line.id = `error-${name}`;
            const ids = new Set((input.getAttribute("aria-describedby") || "").split(" ").filter(Boolean));
            ids.add(line.id);
            input.setAttribute("aria-describedby", [...ids].join(" "));
        }
        function setError(name, message) {
            const line = slot(name);
            if (!line) return false;
            line.textContent = message;
            link(name, line);
            const input = form.elements[name];
            if (input && input.setAttribute && input.type !== "hidden") input.setAttribute("aria-invalid", message ? "true" : "false");
            return true;
        }
        function clearErrors(scope) {
            scope.querySelectorAll("[data-error-for]").forEach((line) => { line.textContent = ""; });
            scope.querySelectorAll("[aria-invalid]").forEach((input) => input.setAttribute("aria-invalid", "false"));
        }
        form.addEventListener("input", (event) => { if (event.target.name) setError(event.target.name, ""); });
        form.addEventListener("change", (event) => { if (event.target.name) setError(event.target.name, ""); });

        function stepOf(name) {
            const target = form.elements[name] || form.querySelector(`[data-error-for="${name}"]`);
            const section = target && target.closest ? target.closest("[data-step]") : null;
            return section ? steps.indexOf(section) : -1;
        }

        function show(index, focus = true) {
            current = index;
            steps.forEach((section, i) => { section.hidden = i !== index; });
            back.hidden = index === 0;
            next.hidden = index === steps.length - 1;
            send.hidden = index !== steps.length - 1;
            if (progress) {
                const title = steps[index].dataset.stepTitle;
                progress.querySelectorAll("[data-progress-step]").forEach((item, i) => {
                    item.classList.toggle("is-done", i < index);
                    item.classList.toggle("is-now", i === index);
                    if (i === index) item.setAttribute("aria-current", "step");
                    else item.removeAttribute("aria-current");
                });
                const bar = progress.querySelector("[data-progress-bar]");
                if (bar) bar.style.width = `${((index + 1) / steps.length) * 100}%`;
                const text = progress.querySelector("[data-progress-text]");
                if (text) text.textContent = `Step ${index + 1} of ${steps.length}: ${title}`;
            }
            // A map drawn while its step was hidden has no size yet.
            window.dispatchEvent(new Event("resize"));
            if (focus) {
                const heading = steps[index].querySelector("h2");
                if (heading) { heading.setAttribute("tabindex", "-1"); heading.focus({preventScroll: true}); }
                window.scrollTo({top: 0, behavior: "smooth"});
            }
        }

        function fieldProblem(input) {
            const state = input.validity;
            if (state.valid) return "";
            if (state.valueMissing) {
                if (input.type === "file") return "Choose a file.";
                return input.tagName === "SELECT" ? "Choose one." : "Fill this in.";
            }
            if (state.customError) return input.validationMessage;
            if (state.patternMismatch || state.typeMismatch) return input.dataset.formatHint || input.validationMessage;
            return input.validationMessage;
        }
        function fileProblem(input) {
            const file = input.files && input.files[0];
            if (!file) return "";
            if (!input.accept.split(",").includes(file.type)) return `${file.name} is not an accepted file type.`;
            if (file.size > MAX_BYTES) return `${file.name} is larger than 10 MB.`;
            return "";
        }

        // Check one step before moving on; errors go next to their fields.
        function checkStep(index) {
            const section = steps[index];
            clearErrors(section);
            let first = null;
            section.querySelectorAll("input, select, textarea").forEach((input) => {
                if (!input.name || input.disabled || input.type === "hidden") return;
                const problem = fieldProblem(input) || (input.type === "file" ? fileProblem(input) : "");
                if (!problem) return;
                setError(input.name, problem);
                if (!first) first = input;
            });
            section.querySelectorAll(".region3-picker").forEach((picker) => {
                const name = `${picker.dataset.prefix}gps_coordinates`;
                if (form.elements[name].value) return;
                // Registering without a pin, said so (capstone ticket 48).
                if (window.fthPinSkip && fthPinSkip.skipped(form, picker.dataset.prefix)) return;
                setError(name, "Place the pin on the map, then tap “Confirm pin”.");
                if (!first) first = picker.querySelector("[data-confirm-pin]");
            });
            if (first) first.focus();
            return !first;
        }

        back.addEventListener("click", () => { status(""); show(current - 1); });
        next.addEventListener("click", () => {
            status("");
            if (checkStep(current)) show(current + 1);
        });

        // Postal codes come with the town picked on the map.
        let postal = null;
        const postalCodes = () => {
            if (!postal) {
                postal = fetch(root.dataset.postalUrl)
                    .then((response) => (response.ok ? response.json() : {zips: {}}))
                    .then((data) => data.zips || {})
                    .catch(() => { postal = null; return {}; });
            }
            return postal;
        };
        form.querySelectorAll(".region3-picker").forEach((picker) => {
            // dashboard/region3_picker.js (shared with other pages) reports
            // the confirmed pin with its coordinates; people see plain words.
            const pinStatus = picker.querySelector("[data-pin-status]");
            new MutationObserver(() => {
                const confirmed = pinStatus.textContent.startsWith("Pin confirmed");
                pinStatus.classList.toggle("is-ok", confirmed);
                if (pinStatus.textContent.startsWith("Pin confirmed:")) pinStatus.textContent = "Pin confirmed. Check the town and barangay above.";
            }).observe(pinStatus, {childList: true, characterData: true, subtree: true});
            let latest = 0;
            picker.addEventListener("region3-locality", async ({detail}) => {
                const ticket = ++latest;
                setError(`${picker.dataset.prefix}gps_coordinates`, "");
                const input = form.elements[`${picker.dataset.prefix}postal_code`];
                if (!input || !root || !root.dataset.postalUrl) return;
                const zips = await postalCodes();
                if (ticket !== latest) return;
                const zip = detail.code ? zips[detail.code] || "" : "";
                input.value = zip;
                input.readOnly = Boolean(zip);
                setError(input.name, "");
            });
        });

        // Document tiles show the chosen file's name, and a preview of a photo.
        form.querySelectorAll(".fth-doc input[type=file]").forEach((input) => {
            const tile = input.closest(".fth-doc");
            const name = tile.querySelector("[data-file-name]");
            const preview = tile.querySelector("[data-preview]");
            input.addEventListener("change", () => {
                const file = input.files[0];
                if (preview && preview.src) URL.revokeObjectURL(preview.src);
                if (preview) { preview.removeAttribute("src"); preview.hidden = true; }
                tile.classList.toggle("is-chosen", Boolean(file));
                if (name) name.textContent = file ? file.name : "";
                if (file && preview && file.type.startsWith("image/")) {
                    preview.src = URL.createObjectURL(file);
                    preview.hidden = false;
                }
                setError(input.name, fileProblem(input));
            });
        });

        // Password rules tick as the user types; the second password must match.
        const password = form.elements.password;
        const confirm = form.elements.password_confirm;
        const ruleList = form.querySelector("[data-password-rules]");
        function checkPasswords() {
            passwordRules(password.value).forEach((rule) => {
                const item = ruleList && ruleList.querySelector(`[data-rule="${rule.key}"]`);
                if (item) item.classList.toggle("is-met", rule.met);
            });
            const unmet = passwordRules(password.value).find((rule) => !rule.met);
            password.setCustomValidity(password.value && unmet ? `${unmet.label}.` : "");
            const same = !confirm.value || confirm.value === password.value;
            confirm.setCustomValidity(same ? "" : "The passwords do not match.");
        }
        password.addEventListener("input", checkPasswords);
        confirm.addEventListener("input", checkPasswords);

        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            for (let i = 0; i < steps.length; i += 1) {
                if (!checkStep(i)) { show(i, false); return; }
            }
            send.disabled = true;
            back.disabled = true;
            try {
                await submit({status: (message) => status(message, "busy")});
                status("Registration sent. Taking you to sign in…", "ok");
            } catch (error) {
                if (!(error instanceof ServerError)) {
                    status(error.message && !/fetch|network/i.test(error.message) ? error.message : "Could not reach Farm to Home. Check your connection and try again.", "error");
                    return;
                }
                const errors = fieldErrors(error.data, aliases);
                let firstStep = -1;
                let firstName = "";
                const loose = [];
                Object.entries(errors).forEach(([name, message]) => {
                    const step = name ? stepOf(name) : -1;
                    if (step < 0 || !setError(name, message)) { loose.push(message); return; }
                    if (firstStep < 0 || step < firstStep) { firstStep = step; firstName = name; }
                });
                const summary = firstStep >= 0 ? `Please fix the marked fields in “${steps[firstStep].dataset.stepTitle}”.` : "";
                status([summary, ...loose].filter(Boolean).join(" ") || error.message, "error");
                if (firstStep >= 0) {
                    show(firstStep, false);
                    const field = form.elements[firstName];
                    const target = field && field.type !== "hidden" ? field : form.querySelector(`[data-error-for="${firstName}"]`)?.closest(".region3-picker")?.querySelector("[data-confirm-pin]");
                    if (target) { target.focus(); target.scrollIntoView({block: "center"}); }
                }
            } finally {
                send.disabled = false;
                back.disabled = false;
            }
        });

        checkPasswords();
        show(0, false);
        return {show, status};
    }

    window.fthRegister = {fieldErrors, passwordRules, serverError, start, MAX_BYTES};
})();

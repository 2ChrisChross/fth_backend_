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

    // What to do about each field (capstone ticket 47, GOV.UK error
    // messages): one message per field, never the browser's own words, which
    // follow the browser's language and suggest nothing. A field's prefix
    // (personal_, farm_, business_, company_) is dropped to find its words.
    const MISSING = {
        username: "Enter a username.",
        phone_number: "Enter your mobile number, like 0917 123 4567.",
        password: "Enter a password.",
        password_confirm: "Type the password again.",
        first_name: "Enter your first name.",
        last_name: "Enter your last name.",
        province: "Choose the province.",
        municipality_city: "Choose the town or city.",
        barangay: "Choose the barangay.",
        house_number: "Enter the house or lot number.",
        street_address: "Enter the street.",
        postal_code: "Enter the 4-digit postal code.",
        farm_size: "Enter the farm size, like 2.5.",
        business_name: "Enter the business name.",
        company_name: "Enter the company name.",
        company_phone: "Enter the company phone number, like 045 123 4567.",
        company_email: "Enter the company email address, like name@example.com.",
        vehicle_model: "Enter the Vehicle's make and model, like Isuzu Elf.",
        vehicle_plate_number: "Enter the plate number.",
        vehicle_max_weight_capacity_kg: "Enter the most the Vehicle can carry, in kg.",
        vehicle_max_volume_capacity_m3: "Enter the Vehicle's load space, in m³.",
        vehicle_body_type: "Choose the body type.",
    };
    const WORDS = {
        enter: (label) => `Enter ${lowerFirst(label)}.`,
        choose: (label) => `Choose ${lowerFirst(label)}.`,
        chooseFile: (label) => (label ? `Choose a file for ${label}.` : "Choose a file."),
        email: "Enter an email address, like name@example.com.",
        tooLong: (max) => `Use ${max} characters or fewer.`,
        check: (label) => (label ? `Check ${lowerFirst(label)}.` : "Check this field."),
        summaryTitle: "There is a problem",
        titlePrefix: "Error: ",
        pin: "Place the pin on the map, then tap “Confirm pin”.",
        unreachable: "Could not reach Farm to Home. Check your connection and try again.",
    };
    const PREFIX = /^(personal|farm|business|company)_/;
    function lowerFirst(text) {
        const value = String(text || "").trim();
        // Keep a word in capitals (an acronym) or a glossary word as written.
        if (/^[A-Z]{2,}/.test(value) || /^(Vehicle|Farm to Home)\b/.test(value)) return value;
        return value.charAt(0).toLowerCase() + value.slice(1);
    }
    function missingWords(name) {
        if (Object.hasOwn(MISSING, name)) return MISSING[name];
        const base = String(name || "").replace(PREFIX, "");
        return Object.hasOwn(MISSING, base) ? MISSING[base] : "";
    }

    // `input` is a form field (or anything shaped like one); `label` is its
    // label's words, used for a field the lists above don't know.
    function fieldMessage(input, label = "") {
        const state = input.validity || {};
        if (state.valid) return "";
        const dataset = input.dataset || {};
        if (state.valueMissing) {
            if (dataset.missing) return dataset.missing;
            if (input.type === "file") return WORDS.chooseFile(label);
            return missingWords(input.name) || (input.tagName === "SELECT" ? WORDS.choose(label) : WORDS.enter(label));
        }
        if (state.customError) return input.validationMessage;
        if (state.patternMismatch || state.typeMismatch) {
            if (dataset.formatHint) return dataset.formatHint;
            if (input.type === "email") return WORDS.email;
            return missingWords(input.name) || WORDS.check(label);
        }
        if (state.tooLong && input.maxLength > 0) return WORDS.tooLong(input.maxLength);
        return WORDS.check(label);
    }

    // The "There is a problem" box: each problem linked to its field's id.
    function errorSummary(problems) {
        return {
            title: WORDS.summaryTitle,
            items: problems.map(({id, message}) => ({href: `#${id}`, text: message})),
        };
    }
    function pageTitle(title, hasErrors) {
        const plainTitle = String(title || "").replace(/^Error: /, "");
        return hasErrors ? `${WORDS.titlePrefix}${plainTitle}` : plainTitle;
    }

    // Date of birth as Day, Month and Year (GOV.UK date input). Gives
    // {value: "YYYY-MM-DD"}, as the API takes, or {error, part}: the part to
    // put the focus on. `today` is "YYYY-MM-DD" in the Philippines.
    const MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"];
    const DATE_WORDS = {
        missing: "Enter your date of birth.",
        part: (part) => `Date of birth must include a ${part}.`,
        real: "Date of birth must be a real date.",
        year: "Year must include 4 numbers.",
        early: "Enter a year after 1900.",
        future: "Date of birth must be in the past.",
    };
    function monthNumber(text) {
        if (/^\d{1,2}$/.test(text)) return Number(text);
        const word = text.toLowerCase();
        // "May", "jan", "Sept", "December": three letters or more of the name.
        const index = word.length >= 3 ? MONTHS.findIndex((month) => month.startsWith(word)) : -1;
        return index >= 0 ? index + 1 : NaN;
    }
    function birthDate({day = "", month = "", year = ""} = {}, today = "") {
        const parts = {day: String(day).trim(), month: String(month).trim(), year: String(year).trim()};
        const empty = Object.keys(parts).filter((part) => !parts[part]);
        if (empty.length === 3) return {error: DATE_WORDS.missing, part: "day"};
        if (empty.length) return {error: DATE_WORDS.part(empty[0]), part: empty[0]};
        const monthValue = monthNumber(parts.month);
        if (!(monthValue >= 1 && monthValue <= 12)) return {error: DATE_WORDS.real, part: "month"};
        if (!/^\d{1,2}$/.test(parts.day)) return {error: DATE_WORDS.real, part: "day"};
        if (!/^\d{4}$/.test(parts.year)) return /^\d+$/.test(parts.year) ? {error: DATE_WORDS.year, part: "year"} : {error: DATE_WORDS.real, part: "year"};
        const dayValue = Number(parts.day);
        const yearValue = Number(parts.year);
        const length = new Date(Date.UTC(yearValue, monthValue, 0)).getUTCDate();
        if (dayValue < 1 || dayValue > length) return {error: DATE_WORDS.real, part: "day"};
        if (yearValue <= 1900) return {error: DATE_WORDS.early, part: "year"};
        const pad = (number) => String(number).padStart(2, "0");
        const value = `${yearValue}-${pad(monthValue)}-${pad(dayValue)}`;
        if (today && value >= today) return {error: DATE_WORDS.future, part: "day"};
        return {value};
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
        const summaryBox = document.querySelector("[data-error-summary]");
        const birth = form.querySelector("[data-date-of-birth]");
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
            let input = form.elements[name];
            // A hidden value (the date of birth) is described on its fieldset.
            if (input && input.type === "hidden") input = input.closest("fieldset");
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
        // A date part's error is the date's.
        const errorName = (input) => (input.dataset && input.dataset.datePart ? "date_of_birth" : input.name);
        form.addEventListener("input", (event) => { if (event.target.name) setError(errorName(event.target), ""); });
        form.addEventListener("change", (event) => { if (event.target.name) setError(errorName(event.target), ""); });

        // The "There is a problem" box at the top (GOV.UK error summary):
        // each problem links to its field; it takes the focus.
        function labelText(input) {
            const label = (input.labels && input.labels[0]) || input.closest(".fth-doc");
            if (!label) return "";
            const copy = label.cloneNode(true);
            copy.querySelectorAll("input, select, textarea, button, .fth-hint, .fth-error, .fth-optional, .fth-doc-counts, .fth-doc-why, .fth-doc-kinds, .fth-doc-file").forEach((node) => node.remove());
            return copy.textContent.replace(/\s+/g, " ").trim();
        }
        function idOf(element, fallback) {
            if (!element.id) element.id = document.getElementById(fallback) ? `field-${fallback}` : fallback;
            return element.id;
        }
        function showSummary(problems) {
            document.title = pageTitle(document.title, problems.length > 0);
            if (!summaryBox) return;
            const list = summaryBox.querySelector("[data-error-summary-list]");
            const {title, items} = errorSummary(problems);
            const heading = summaryBox.querySelector("h2");
            if (heading) heading.textContent = title;
            list.replaceChildren(...items.map(({href, text}) => {
                const item = document.createElement("li");
                const anchor = document.createElement("a");
                anchor.href = href;
                anchor.textContent = text;
                item.append(anchor);
                return item;
            }));
            summaryBox.hidden = !problems.length;
            if (problems.length) summaryBox.focus();
        }
        if (summaryBox) {
            summaryBox.addEventListener("click", (event) => {
                const anchor = event.target.closest && event.target.closest("a[href^='#']");
                const target = anchor && document.getElementById(anchor.getAttribute("href").slice(1));
                if (!target) return;
                event.preventDefault();
                target.focus({preventScroll: true});
                (target.closest(".fth-field, .fth-doc, .fth-pin-confirm") || target).scrollIntoView({block: "center"});
            });
        }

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

        const fieldProblem = (input) => fieldMessage(input, labelText(input));
        function fileProblem(input) {
            const file = input.files && input.files[0];
            if (!file) return "";
            if (!input.accept.split(",").includes(file.type)) return `${file.name} is not an accepted file type.`;
            if (file.size > MAX_BYTES) return `${file.name} is larger than 10 MB.`;
            return "";
        }

        // The date of birth from its three parts, into the hidden field the
        // portal's script sends.
        const manilaToday = () => new Date().toLocaleDateString("en-CA", {timeZone: "Asia/Manila"});
        function checkBirthDate(problems) {
            const parts = {};
            birth.querySelectorAll("[data-date-part]").forEach((input) => { parts[input.dataset.datePart] = input; });
            const answer = birthDate({day: parts.day.value, month: parts.month.value, year: parts.year.value}, manilaToday());
            form.elements.date_of_birth.value = answer.value || "";
            if (!answer.error) return;
            setError("date_of_birth", answer.error);
            const whole = !parts.day.value.trim() && !parts.month.value.trim() && !parts.year.value.trim();
            Object.values(parts).forEach((input) => { if (whole || input === parts[answer.part]) input.setAttribute("aria-invalid", "true"); });
            problems.push({id: idOf(parts[answer.part], `date_of_birth_${answer.part}`), message: answer.error});
        }

        // Check one step before moving on; errors go next to their fields
        // and in the summary at the top.
        function checkStep(index, summarise = true) {
            const section = steps[index];
            clearErrors(section);
            const problems = [];
            section.querySelectorAll("input, select, textarea").forEach((input) => {
                if (!input.name || input.disabled || input.type === "hidden" || input.dataset.datePart) return;
                const problem = fieldProblem(input) || (input.type === "file" ? fileProblem(input) : "");
                if (!problem) return;
                setError(input.name, problem);
                problems.push({id: idOf(input, input.name), message: problem});
            });
            if (birth && section.contains(birth)) checkBirthDate(problems);
            section.querySelectorAll(".region3-picker").forEach((picker) => {
                const name = `${picker.dataset.prefix}gps_coordinates`;
                if (form.elements[name].value) return;
                // Registering without a pin, said so (capstone ticket 48).
                if (window.fthPinSkip && fthPinSkip.skipped(form, picker.dataset.prefix)) return;
                setError(name, WORDS.pin);
                problems.push({id: idOf(picker.querySelector("[data-confirm-pin]"), `${picker.dataset.prefix}confirm_pin`), message: WORDS.pin});
            });
            if (summarise || problems.length) showSummary(problems);
            return !problems.length;
        }

        back.addEventListener("click", () => { status(""); showSummary([]); show(current - 1); });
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
                if (!checkStep(i, false)) { show(i, false); return; }
            }
            showSummary([]);
            send.disabled = true;
            back.disabled = true;
            try {
                await submit({status: (message) => status(message, "busy")});
                status("Registration sent. Taking you to sign in…", "ok");
            } catch (error) {
                if (!(error instanceof ServerError)) {
                    status(error.message && !/fetch|network/i.test(error.message) ? error.message : WORDS.unreachable, "error");
                    return;
                }
                const errors = fieldErrors(error.data, aliases);
                let firstStep = -1;
                const placed = [];
                const loose = [];
                Object.entries(errors).forEach(([name, message]) => {
                    const step = name ? stepOf(name) : -1;
                    if (step < 0 || !setError(name, message)) { loose.push(message); return; }
                    placed.push({name, step, message});
                    if (firstStep < 0 || step < firstStep) firstStep = step;
                });
                const words = loose.join(" ") || (firstStep < 0 ? error.message : "");
                status(words, words ? "error" : "");
                if (firstStep >= 0) {
                    show(firstStep, false);
                    // The summary lists this step's problems, each linked to
                    // its field (a hidden value links to what sets it).
                    showSummary(placed.filter(({step}) => step === firstStep).map(({name, message}) => {
                        const field = form.elements[name];
                        const line = form.querySelector(`[data-error-for="${name}"]`);
                        const target = field && field.type !== "hidden" ? field
                            : line?.closest(".region3-picker")?.querySelector("[data-confirm-pin]")
                            || line?.closest("fieldset")?.querySelector("input:not([type=hidden])");
                        return target ? {id: idOf(target, name), message} : null;
                    }).filter(Boolean));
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

    window.fthRegister = {fieldErrors, passwordRules, fieldMessage, errorSummary, pageTitle, birthDate, serverError, start, MAX_BYTES};
})();

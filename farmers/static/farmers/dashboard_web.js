(() => {
    "use strict";

    const SQUARE_METERS = {hectare: 10000, square_meter: 1, square_yard: 0.83612736};
    const UNIT_NAMES = {hectare: "ha", square_meter: "m²", square_yard: "sq yd"};
    const VIEWS = ["home", "farms", "orders", "messages", "notifications", "profile"];
    const CALENDAR_DATES = [
        "land_preparation_start", "land_preparation_end",
        "planting_start", "planting_end",
        "harvesting_start", "harvesting_end",
        "delivery_date",
    ];
    const loginUrl = document.body.dataset.loginUrl;
    const banner = document.getElementById("banner");
    const cropDialog = document.getElementById("crop-dialog");
    const cropForm = document.getElementById("crop-form");
    const calendarDialog = document.getElementById("calendar-dialog");
    const calendarForm = document.getElementById("calendar-form");
    const personalForm = document.getElementById("personal-form");
    const phoneForm = document.getElementById("phone-form");
    const passwordForm = document.getElementById("password-form");
    const farmDialog = document.getElementById("farm-dialog");
    const farmForm = document.getElementById("farm-form");
    const photosDialog = document.getElementById("photos-dialog");
    const photosForm = document.getElementById("photos-form");
    const expensesDialog = document.getElementById("expenses-dialog");
    const expenseForm = document.getElementById("expense-form");
    const expensesList = document.getElementById("expenses-list");
    const expensesResult = document.getElementById("expenses-result");
    const expensesRetry = document.getElementById("expenses-retry");
    const photoInput = document.getElementById("photo-input");
    const SIZE_NAMES = {hectare: "hectares", square_meter: "square meters", square_yard: "square yards"};
    let profile = null;

    function node(tag, text, className) {
        const element = document.createElement(tag);
        if (text !== undefined && text !== null) element.textContent = text;
        if (className) element.className = className;
        return element;
    }

    function leave() {
        portal.clearTokens();
        location.href = loginUrl;
    }

    function formatArea(hectares) {
        const unit = profile && SQUARE_METERS[profile.preferred_area_unit] ? profile.preferred_area_unit : "hectare";
        const value = (Number(hectares) * 10000) / SQUARE_METERS[unit];
        return `${value.toLocaleString("en-US", {maximumFractionDigits: 2})} ${UNIT_NAMES[unit]}`;
    }

    function formatAddress(address) {
        if (!address) return "No address on file";
        return [address.street_address, address.barangay, address.municipality_city, address.province, address.postal_code]
            .filter(Boolean).join(", ");
    }

    function showView() {
        const name = VIEWS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "home";
        document.querySelectorAll("[data-panel]").forEach((panel) => {
            panel.hidden = panel.dataset.panel !== name;
        });
        document.querySelectorAll("[data-view]").forEach((link) => {
            const active = link.dataset.view === name;
            link.classList.toggle("active", active);
            if (active) link.setAttribute("aria-current", "page");
            else link.removeAttribute("aria-current");
        });
        if (name === "messages") {
            window.messaging.refresh();
            loadMessageContacts().catch((error) => showBanner(error.message));
        }
    }

    async function loadMessageContacts() {
        const orders = await portal.api("/api/farmers/orders/");
        if (!orders.ok) throw new Error("Could not load message contacts.");
        const contacts = document.getElementById("message-contacts");
        contacts.replaceChildren();
        if (!orders.data.length) contacts.append(node("p", "No order contacts yet."));
        orders.data.forEach((order) => {
            const row = node("p", `Order #${order.order_id} `);
            [[order.buyer_id, "Message buyer"], [order.delivery_manager_id, "Message Mover"]].forEach(([id, label]) => {
                if (!id) return;
                const button = node("button", label, "secondary small");
                button.type = "button";
                button.addEventListener("click", () => window.messaging.start(id).catch((error) => showBanner(error.message)));
                row.append(button);
            });
            contacts.append(row);
        });
    }

    function renderHome() {
        document.getElementById("greeting-name").textContent = profile.first_name || profile.username || "Farmer";
        document.getElementById("verified-tick").hidden = profile.is_verified !== 1;
    }

    const state = {farms: [], listings: [], calendars: {}, pricing: {}, cropTypes: null, savedListing: null};

    function localDate() {
        const now = new Date();
        return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
    }

    function formatDate(value) {
        if (!value) return "Not set";
        return new Date(`${value}T00:00:00`).toLocaleDateString("en-US", {month: "short", day: "numeric", year: "numeric"});
    }

    function formatRange(start, end) {
        if (!start && !end) return "Not set";
        if (start && end && start !== end) return `${formatDate(start)} – ${formatDate(end)}`;
        return formatDate(start || end);
    }

    const CROP_STAGE_LABELS = {
        land_preparation: "Land preparation",
        planting: "Planting",
        growing: "Growing",
        harvesting: "Harvesting",
        packing: "Packing",
        ready_for_delivery: "Ready for delivery",
        delivered: "Delivered",
    };

    function hasCalendar(calendar) {
        return Boolean(calendar) && (CALENDAR_DATES.some((field) => calendar[field]) || Boolean(calendar.crop_stage));
    }

    function calendarSummary(calendar) {
        const stages = node("dl", null, "calendar-stages");
        const rows = [
            ["Land preparation", formatRange(calendar.land_preparation_start, calendar.land_preparation_end)],
            ["Planting", formatRange(calendar.planting_start, calendar.planting_end)],
            ["Harvesting", formatRange(calendar.harvesting_start, calendar.harvesting_end)],
        ];
        if (calendar.packing_duration_days !== null && calendar.packing_duration_days !== undefined) {
            rows.push(["Packing", `${calendar.packing_duration_days} day(s)`]);
        }
        if (calendar.expected_quantity_kg) {
            rows.push(["Expected quantity", `${Number(calendar.expected_quantity_kg).toLocaleString("en-US")} kg`]);
        }
        if (calendar.delivery_date) rows.push(["Delivery", formatDate(calendar.delivery_date)]);
        if (calendar.crop_stage) rows.push(["Crop stage", CROP_STAGE_LABELS[calendar.crop_stage] || calendar.crop_stage]);
        rows.forEach(([label, value]) => {
            const cell = node("div");
            cell.append(node("dt", label), node("dd", value));
            stages.append(cell);
        });
        return stages;
    }

    function thumb(url, label, small) {
        if (url) {
            const image = node("img", null, `thumb ${small ? "small-thumb" : ""}`);
            image.src = url;
            image.alt = label;
            image.loading = "lazy";
            return image;
        }
        return node("div", "No photo", `thumb thumb-empty ${small ? "small-thumb" : ""}`);
    }

    function actionButton(text, className, handler) {
        const button = node("button", text, className);
        button.type = "button";
        button.addEventListener("click", handler);
        return button;
    }

    // Opens the file picker once and resolves with the chosen file (or null).
    function pickFile() {
        return new Promise((resolve) => {
            photoInput.value = "";
            photoInput.onchange = () => resolve(photoInput.files[0] || null);
            photoInput.click();
        });
    }

    async function changePhoto(url, purpose, replaceBody) {
        const file = await pickFile();
        if (!file) return;
        const problem = portal.checkImage(file);
        if (problem) return showBanner(problem);
        try {
            const token = await portal.uploadImage(file, purpose);
            const result = await portal.api(url, {method: "PUT", body: JSON.stringify({upload_token: token, ...replaceBody})});
            if (!result.ok) return showBanner(failure(result));
            await reloadFarmData();
        } catch (error) {
            showBanner(error.message || "The photo could not be uploaded.");
        }
    }

    async function removePhoto(url) {
        if (!window.confirm("Remove this photo?")) return;
        const result = await portal.api(url, {method: "DELETE"});
        if (!result.ok) return showBanner(failure(result));
        await reloadFarmData();
    }

    function showBanner(message) {
        banner.textContent = message;
        banner.hidden = false;
        window.scrollTo({top: 0, behavior: "smooth"});
    }

    function validPricing(data, listingId) {
        if (!data || data.listing_id !== listingId ||
            typeof data.markup_per_kg !== "string" ||
            !/^\d+\.\d{2}$/.test(data.markup_per_kg)) return false;
        if (data.unavailable_reason === "no_expenses" || data.unavailable_reason === "missing_quantity") {
            return data.suggested_price_per_kg === null;
        }
        return data.unavailable_reason === null &&
            typeof data.suggested_price_per_kg === "string" &&
            /^\d+\.\d{2}$/.test(data.suggested_price_per_kg);
    }

    function priceSuggestion(listing) {
        const section = node("section", null, "price-suggestion");
        const label = node("p", null, "suggested-price");
        label.setAttribute("role", "status");
        const status = node("p", "Saved to your account; the listing price is unchanged.", "field-hint");
        const form = node("form", null, "markup-form");
        const inputLabel = node("label", "Markup per kg (₱)");
        const input = document.createElement("input");
        input.type = "number";
        input.min = "0";
        input.max = "9999999999.99";
        input.step = "0.01";
        input.required = true;
        input.setAttribute("inputmode", "decimal");
        inputLabel.append(input);
        const save = node("button", "Save markup", "secondary small");
        save.type = "submit";
        form.append(inputLabel, save);
        function updatePrice() {
            const pricing = state.pricing[listing.listing_id];
            input.disabled = !pricing;
            save.disabled = !pricing;
            if (!pricing) {
                input.value = "";
                label.textContent = "Suggested price unavailable: could not load pricing. Refresh the page to retry.";
            } else if (pricing.unavailable_reason === "no_expenses") {
                input.value = pricing.markup_per_kg;
                label.textContent = "Add an operating expense to see a suggested price.";
            } else if (pricing.unavailable_reason === "missing_quantity") {
                input.value = pricing.markup_per_kg;
                label.textContent = "Set an expected quantity greater than zero to see a suggested price.";
            } else {
                input.value = pricing.markup_per_kg;
                const price = pricing.suggested_price_per_kg;
                if (typeof price !== "string" || !/^\d+\.\d{2}$/.test(price)) {
                    label.textContent = "Suggested price unavailable: invalid pricing data.";
                } else {
                    const [whole, cents] = price.split(".");
                    label.textContent = `Suggested price: ₱${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}.${cents}/kg`;
                }
            }
        }
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            if (!form.reportValidity() || !/^\d+(?:\.\d{1,2})?$/.test(input.value)) {
                status.textContent = "Enter a non-negative markup with up to two decimal places.";
                status.className = "field-hint error";
                return;
            }
            input.disabled = true;
            save.disabled = true;
            try {
                const result = await portal.api(`/api/farmers/listings/${listing.listing_id}/pricing/`, {
                    method: "PATCH",
                    body: JSON.stringify({markup_per_kg: input.value}),
                });
                if (!result.ok) {
                    status.textContent = failure(result);
                    status.className = "field-hint error";
                    return;
                }
                if (!validPricing(result.data, listing.listing_id)) {
                    state.pricing[listing.listing_id] = null;
                    updatePrice();
                    status.textContent = "Markup was saved, but pricing could not be read. Refresh the page.";
                    status.className = "field-hint error";
                    return;
                }
                state.pricing[listing.listing_id] = result.data;
                updatePrice();
                status.textContent = "Markup saved to your account; listing price is unchanged.";
                status.className = "field-hint";
            } catch (error) {
                status.textContent = "Could not save markup. Check your connection and try again.";
                status.className = "field-hint error";
            } finally {
                input.disabled = !state.pricing[listing.listing_id];
                save.disabled = !state.pricing[listing.listing_id];
            }
        });
        updatePrice();
        section.append(label, form, status);
        return section;
    }

    // "For sale": the Listing's stock, price per kg and Listed/Hidden, saved
    // through the Listing update. Errors show next to their field.
    function saleForm(listing) {
        const form = node("form", null, "sale-form");
        form.noValidate = true;
        form.append(node("h4", "For sale"));
        const fields = node("div", null, "sale-fields");
        const errors = {};
        function amountField(name, labelText, value, decimals) {
            const id = `sale-${listing.listing_id}-${name}`;
            const label = node("label", labelText);
            label.htmlFor = id;
            const input = document.createElement("input");
            input.id = id;
            input.name = name;
            input.type = "text";
            input.setAttribute("inputmode", "decimal");
            input.autocomplete = "off";
            input.value = Number(value) ? (decimals ? Number(value).toFixed(2) : String(Number(value))) : "0";
            const error = node("p", "", "field-error");
            error.id = `${id}-error`;
            error.setAttribute("aria-live", "polite");
            input.setAttribute("aria-describedby", error.id);
            errors[name] = {input, error};
            const wrap = node("div", null, "sale-field");
            wrap.append(label, input, error);
            fields.append(wrap);
            return input;
        }
        const stock = amountField("available_stock_kg", "Stock (kg)", listing.available_stock_kg);
        const price = amountField("price_per_kg", "Price per kg (₱)", listing.price_per_kg, true);
        form.append(fields);
        const listedLabel = node("label", null, "sale-listed");
        const listed = document.createElement("input");
        listed.type = "checkbox";
        listed.name = "is_active";
        listed.checked = Boolean(listing.is_active);
        listedLabel.append(listed, node("span", "Listed: Buyers can see and order it"));
        form.append(listedLabel);
        const save = node("button", "Save", "primary small");
        save.type = "submit";
        const status = node("p", "", "sale-status");
        status.setAttribute("role", "status");
        const actions = node("div", null, "sale-actions");
        actions.append(save, status);
        form.append(actions);

        function showErrors(found) {
            Object.entries(errors).forEach(([name, {input, error}]) => {
                const message = found[name] || "";
                error.textContent = message;
                if (message) input.setAttribute("aria-invalid", "true");
                else input.removeAttribute("aria-invalid");
            });
            const first = Object.keys(errors).find((name) => found[name]);
            if (first) errors[first].input.focus();
        }
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            status.textContent = "";
            const {errors: found, body} = window.listingSale.check(
                {stock: stock.value, price: price.value, listed: listed.checked}, listing);
            showErrors(found);
            if (!body) return;
            if (!Object.keys(body).length) {
                status.textContent = "Nothing to save: no changes.";
                return;
            }
            save.disabled = true;
            let result;
            try {
                result = await portal.api(`/api/farmers/listings/${listing.listing_id}/`, {method: "PATCH", body: JSON.stringify(body)});
            } catch (error) {
                status.textContent = "Could not save. Check your connection and try again.";
                save.disabled = false;
                return;
            }
            save.disabled = false;
            if (!result.ok) {
                const data = result.data || {};
                const fieldErrors = {};
                Object.keys(errors).forEach((name) => {
                    if (data[name]) fieldErrors[name] = [].concat(data[name]).join(" ");
                });
                showErrors(fieldErrors);
                if (!Object.keys(fieldErrors).length) status.textContent = failure(result);
                return;
            }
            state.savedListing = listing.listing_id;
            try {
                await reloadFarmData();
            } catch (error) {
                status.textContent = "Saved. Refresh the page to see the change.";
            }
        });
        if (state.savedListing === listing.listing_id) {
            state.savedListing = null;
            status.textContent = window.listingSale.savedNote(listing, state.calendars[listing.listing_id]);
        }
        return form;
    }

    function cropCard(listing) {
        const card = node("div", null, "crop-card");
        const head = node("header");
        const title = node("div", null, "crop-title");
        const names = node("div");
        const stockSet = Number(listing.available_stock_kg) > 0 || Number(listing.price_per_kg) > 0;
        const typeLabel = listing.title && listing.crop_name && listing.title !== listing.crop_name
            ? `${listing.crop_name}${listing.batch_number ? ` · Batch ${listing.batch_number}` : ""}`
            : (listing.batch_number ? `Batch ${listing.batch_number}` : "");
        names.append(
            node("strong", listing.title || listing.crop_name || "Crop"),
            ...(typeLabel ? [node("span", typeLabel, "muted")] : []),
            node("span", stockSet
                ? `${Number(listing.available_stock_kg).toLocaleString("en-US")} kg at ₱${Number(listing.price_per_kg).toLocaleString("en-US")}/kg`
                : "Stock and price not set yet", "muted"),
        );
        title.append(thumb(listing.image_url, `${listing.crop_name || "Crop"} photo`, true), names);
        head.append(title, node("span", listing.is_active ? "Listed" : "Hidden", `pill ${listing.is_active ? "on" : ""}`));
        card.append(head, saleForm(listing));

        const calendar = state.calendars[listing.listing_id];
        const calendarSet = hasCalendar(calendar);
        if (calendarSet) {
            card.append(calendarSummary(calendar));
        } else {
            card.append(node("p", "No crop calendar yet.", "muted"));
        }
        card.append(node("p", listing.farmer_delivers ? "Delivered orders: you deliver them yourself." : "Delivered orders: a Mover carries them.", "muted"));
        card.append(priceSuggestion(listing));
        const row = node("div", null, "button-row");
        row.append(
            actionButton(calendarSet ? "Edit calendar" : "Add calendar", calendarSet ? "secondary small" : "primary small",
                () => openCalendarDialog(listing, calendar)),
            actionButton("Operating expenses", "secondary small", () => openExpensesDialog(listing)),
            actionButton(listing.image_url ? "Change crop photo" : "Add crop photo", "secondary small",
                () => changePhoto(`/api/farmers/v2/crops/${listing.crop_id}/photo/`, "crop_photo")),
            actionButton("Growth photos", "secondary small", () => openPhotosDialog(listing)),
        );
        // Who carries delivered v3 Orders on this Listing: the Farmer, or a Mover.
        row.append(actionButton(listing.farmer_delivers ? "Let Movers deliver" : "I'll deliver myself", "secondary small", async () => {
            const next = !listing.farmer_delivers;
            const question = next
                ? "Deliver this crop's orders yourself? New orders that choose delivery will be yours to carry, and you earn their Delivery Fee."
                : "Let Movers deliver this crop's new orders?";
            if (!window.confirm(question)) return;
            const result = await portal.api(`/api/farmers/listings/${listing.listing_id}/`, {method: "PATCH", body: JSON.stringify({farmer_delivers: next})});
            if (!result.ok) return showBanner(failure(result));
            await reloadFarmData();
        }));
        if (listing.image_url) {
            row.append(actionButton("Remove crop photo", "secondary small danger",
                () => removePhoto(`/api/farmers/v2/crops/${listing.crop_id}/photo/`)));
        }
        card.append(row);
        return card;
    }

    function renderFarms() {
        const farms = state.farms;
        const list = document.getElementById("farm-list");
        list.replaceChildren();
        document.getElementById("farm-empty").hidden = farms.length > 0;
        document.getElementById("farm-unit-note").textContent = profile.preferred_area_unit
            ? `Sizes are shown in your preferred unit (${UNIT_NAMES[profile.preferred_area_unit] || "ha"}).`
            : "Sizes are shown in hectares.";
        farms.forEach((farm, index) => {
            const card = node("article", null, "card");
            const head = node("div", null, "farm-head");
            const info = node("div", null, "card-top");
            const text = node("div");
            text.append(
                node("h2", farm.farm_name || `Farm ${index + 1}`),
                node("p", formatArea(farm.farm_size_hectares), "stat-value"),
                node("p", formatAddress(farm.address), "muted"),
            );
            info.append(thumb(farm.photo_url, "Farm photo"), text);
            const buttons = node("div", null, "button-row");
            buttons.append(
                actionButton("Add crop", "primary small", () => openCropDialog(farm)),
                actionButton(farm.photo_url ? "Change photo" : "Add photo", "secondary small",
                    () => changePhoto(`/api/farmers/v2/farms/${farm.farm_id}/photo/`, "farm_photo")),
            );
            if (farm.photo_url) {
                buttons.append(actionButton("Remove photo", "secondary small danger",
                    () => removePhoto(`/api/farmers/v2/farms/${farm.farm_id}/photo/`)));
            }
            head.append(info, buttons);
            card.append(head);

            const section = node("div", null, "farm-crops");
            section.append(node("h3", "Crops"));
            const crops = state.listings.filter((listing) => listing.farm_id === farm.farm_id);
            if (!crops.length) {
                section.append(node("p", "No crops on this farm yet. Add a crop to start a crop calendar.", "empty"));
            }
            crops.forEach((listing) => section.append(cropCard(listing)));
            card.append(section);
            list.append(card);
        });
    }

    async function loadCropTypes() {
        if (state.cropTypes) return state.cropTypes;
        const result = await portal.api("/api/farmers/crop-types/");
        state.cropTypes = result.ok ? result.data : [];
        return state.cropTypes;
    }

    function setResult(form, message, ok) {
        const result = form.querySelector("[data-result]");
        result.textContent = message;
        result.className = `form-result ${ok ? "ok" : "error"}`;
    }

    let activeFarm = null;
    async function openCropDialog(farm) {
        activeFarm = farm;
        cropForm.reset();
        setResult(cropForm, "", true);
        const select = cropForm.elements.crop_type_id;
        const types = await loadCropTypes();
        select.replaceChildren(...types.map((type) => {
            const option = node("option", type.crop_name);
            option.value = type.crop_type_id;
            return option;
        }));
        if (!types.length) setResult(cropForm, "No crop types are available yet. Please contact staff.", false);
        cropDialog.showModal();
    }

    let activeListing = null;
    function openCalendarDialog(listing, calendar) {
        activeListing = listing;
        calendarForm.reset();
        setResult(calendarForm, "", true);
        document.getElementById("calendar-title").textContent = `Calendar for ${listing.crop_name || listing.title}`;
        if (calendar) {
            [...CALENDAR_DATES, "packing_duration_days", "expected_quantity_kg", "crop_stage"].forEach((field) => {
                calendarForm.elements[field].value = calendar[field] ?? "";
            });
        }
        calendarDialog.showModal();
    }

    async function reloadFarmData() {
        const [farms, listings] = await Promise.all([
            portal.api("/api/farmers/farms/"),
            portal.api("/api/farmers/listings/"),
        ]);
        if (!farms.ok || !listings.ok) throw new Error("data");
        state.farms = farms.data;
        state.listings = listings.data;
        const [calendars, pricing] = await Promise.all([
            Promise.all(listings.data.map((listing) =>
                portal.api(`/api/farmers/listings/${listing.listing_id}/calendar/`).catch(() => null))),
            Promise.all(listings.data.map((listing) =>
                portal.api(`/api/farmers/listings/${listing.listing_id}/pricing/`).catch(() => null))),
        ]);
        state.calendars = {};
        state.pricing = {};
        listings.data.forEach((listing, index) => {
            if (calendars[index] && calendars[index].ok) {
                state.calendars[listing.listing_id] = calendars[index].data;
            }
            state.pricing[listing.listing_id] = pricing[index] && pricing[index].ok &&
                validPricing(pricing[index].data, listing.listing_id) ? pricing[index].data : null;
        });
        renderFarms();
        renderCrops(state.listings);
    }

    function renderCrops(listings) {
        const list = document.getElementById("crop-list");
        list.replaceChildren();
        document.getElementById("crop-empty").hidden = listings.length > 0;
        listings.forEach((listing) => {
            const item = node("li");
            const text = node("div");
            text.append(
                node("strong", listing.title || listing.crop_name || "Crop"),
                node("span", `${Number(listing.available_stock_kg || 0).toLocaleString("en-US")} kg available`, "muted"),
            );
            item.append(text, node("span", listing.is_active ? "Listed" : "Hidden", `pill ${listing.is_active ? "on" : ""}`));
            list.append(item);
        });
    }

    function renderProfile() {
        const details = document.getElementById("profile-details");
        details.replaceChildren();
        const name = [profile.first_name, profile.middle_name, profile.last_name].filter(Boolean).join(" ");
        const rows = [
            ["Name", name],
            ["Username", profile.username],
            ["Phone", profile.phone_number],
            ["Account", profile.is_verified === 1 ? "Verified" : "Not verified"],
            ["Preferred area unit", profile.preferred_area_unit ? UNIT_NAMES[profile.preferred_area_unit] : "Hectares"],
        ];
        rows.forEach(([label, value]) => {
            details.append(node("dt", label), node("dd", value || "-"));
        });
    }

    function fillPersonalForm() {
        personalForm.elements.first_name.value = profile.first_name || "";
        personalForm.elements.middle_name.value = profile.middle_name || "";
        personalForm.elements.last_name.value = profile.last_name || "";
        personalForm.elements.username.value = profile.username || "";
    }

    async function submitForm(form, work) {
        const buttons = form.querySelectorAll("button");
        buttons.forEach((button) => { button.disabled = true; });
        try {
            await work();
        } catch (error) {
            setResult(form, "Something went wrong reaching the server. Try again.", false);
        } finally {
            buttons.forEach((button) => { button.disabled = false; });
        }
    }

    function failure(result) {
        return result.status === 429
            ? "Too many attempts. Wait a while and try again."
            : portal.flatten(result.data) || "Could not save your changes.";
    }

    let expenseListing = null;
    let editingExpense = null;
    let expensesBusy = false;

    function expenseMessage(message, ok) {
        expensesResult.textContent = message;
        expensesResult.className = `form-result ${ok ? "ok" : "error"}`;
    }

    function setExpenseBusy(busy) {
        expensesBusy = busy;
        expensesDialog.querySelectorAll("button, input").forEach((element) => {
            element.disabled = busy;
        });
    }

    function resetExpenseForm(expense = null) {
        editingExpense = expense;
        expenseForm.reset();
        expenseForm.elements.tag.value = expense ? expense.tag : "";
        expenseForm.elements.amount.value = expense ? expense.amount : "";
        expenseForm.elements.expense_date.value = expense ? (expense.expense_date || "") : localDate();
        expenseForm.elements.expense_date.required = !expense || Boolean(expense.expense_date);
        document.getElementById("expense-date-hint").hidden = !expense || Boolean(expense.expense_date);
        document.getElementById("expense-form-title").textContent = expense ? "Edit expense" : "Add expense";
        document.getElementById("expense-save").textContent = expense ? "Save changes" : "Add expense";
        document.getElementById("expense-cancel").hidden = !expense;
    }

    function expenseUrl() {
        return `/api/farmers/listings/${expenseListing.listing_id}/expenses/`;
    }

    async function loadExpenses(savedMessage = "") {
        expensesRetry.hidden = true;
        let result;
        try {
            result = await portal.api(expenseUrl());
        } catch (error) {
            state.pricing[expenseListing.listing_id] = null;
            renderFarms();
            expensesList.replaceChildren();
            expensesRetry.hidden = false;
            expenseMessage(`${savedMessage}Could not load expenses. Check your connection and retry.`, false);
            return false;
        }
        if (!result.ok || !Array.isArray(result.data)) {
            state.pricing[expenseListing.listing_id] = null;
            renderFarms();
            expensesList.replaceChildren();
            expensesRetry.hidden = false;
            const detail = result.ok ? "The server returned invalid expense data." : failure(result);
            expenseMessage(`${savedMessage}Could not load expenses: ${detail}`, false);
            return false;
        }
        expensesList.replaceChildren();
        if (!result.data.length) {
            expensesList.append(node("p", "No expenses recorded yet.", "empty"));
        }
        result.data.forEach((expense) => {
            const item = node("div", null, "expense-item");
            const details = node("div");
            details.append(
                node("strong", expense.tag),
                node("span", `₱${Number(expense.amount).toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2})} · ${expense.expense_date ? formatDate(expense.expense_date) : "Date not recorded"}`, "muted"),
            );
            const actions = node("div", null, "button-row");
            actions.append(
                actionButton("Edit", "secondary small", () => {
                    resetExpenseForm(expense);
                    expenseMessage("", true);
                    expenseForm.elements.tag.focus();
                }),
                actionButton("Delete", "secondary small danger", () => deleteExpense(expense)),
            );
            item.append(details, actions);
            expensesList.append(item);
        });
        try {
            const pricing = await portal.api(`/api/farmers/listings/${expenseListing.listing_id}/pricing/`);
            state.pricing[expenseListing.listing_id] = pricing.ok &&
                validPricing(pricing.data, expenseListing.listing_id) ? pricing.data : null;
        } catch (error) {
            state.pricing[expenseListing.listing_id] = null;
        }
        renderFarms();
        if (!state.pricing[expenseListing.listing_id]) {
            expenseMessage(`${savedMessage}Could not refresh suggested pricing. Refresh the page to retry.`, false);
            return false;
        }
        return true;
    }

    async function openExpensesDialog(listing) {
        expenseListing = listing;
        resetExpenseForm();
        expenseMessage("", true);
        document.getElementById("expenses-title").textContent =
            `Operating expenses: ${listing.title || listing.crop_name || "Crop"}`;
        expensesList.replaceChildren(node("p", "Loading expenses...", "muted"));
        expensesDialog.showModal();
        setExpenseBusy(true);
        await loadExpenses();
        setExpenseBusy(false);
    }

    async function deleteExpense(expense) {
        if (!window.confirm("Delete this expense? This cannot be undone.")) return;
        setExpenseBusy(true);
        try {
            const result = await portal.api(`${expenseUrl()}${expense.expense_id}/`, {method: "DELETE"});
            if (!result.ok) {
                expenseMessage(failure(result), false);
                return;
            }
            if (editingExpense && editingExpense.expense_id === expense.expense_id) resetExpenseForm();
            if (await loadExpenses("Expense deleted. ")) expenseMessage("Expense deleted.", true);
        } catch (error) {
            expenseMessage("Could not delete the expense. Check your connection and try again.", false);
        } finally {
            setExpenseBusy(false);
        }
    }

    expensesDialog.addEventListener("cancel", (event) => {
        if (expensesBusy) event.preventDefault();
    });
    document.getElementById("expense-cancel").addEventListener("click", () => {
        resetExpenseForm();
        expenseMessage("", true);
    });
    expensesRetry.addEventListener("click", async () => {
        setExpenseBusy(true);
        if (await loadExpenses()) expenseMessage("", true);
        setExpenseBusy(false);
    });
    expenseForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!expenseForm.reportValidity() || !expenseListing) return;
        const body = {
            tag: expenseForm.elements.tag.value.trim(),
            amount: expenseForm.elements.amount.value,
            expense_date: expenseForm.elements.expense_date.value || null,
        };
        if (!body.tag) {
            expenseMessage("Enter a description for the expense.", false);
            return;
        }
        const url = editingExpense ? `${expenseUrl()}${editingExpense.expense_id}/` : expenseUrl();
        const method = editingExpense ? "PATCH" : "POST";
        setExpenseBusy(true);
        try {
            const result = await portal.api(url, {method, body: JSON.stringify(body)});
            if (!result.ok) {
                expenseMessage(failure(result), false);
                return;
            }
            resetExpenseForm();
            if (await loadExpenses("Expense saved. ")) expenseMessage("Expense saved.", true);
        } catch (error) {
            expenseMessage("Could not save the expense. Check your connection and try again.", false);
        } finally {
            setExpenseBusy(false);
        }
    });

    personalForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (!personalForm.reportValidity()) return;
        submitForm(personalForm, async () => {
            const e = personalForm.elements;
            const result = await portal.api("/api/farmers/me/", {
                method: "PATCH",
                body: JSON.stringify({
                    first_name: e.first_name.value.trim(),
                    middle_name: e.middle_name.value.trim() || null,
                    last_name: e.last_name.value.trim(),
                    username: e.username.value.trim(),
                }),
            });
            if (!result.ok) return setResult(personalForm, failure(result), false);
            profile = result.data;
            renderHome();
            renderProfile();
            fillPersonalForm();
            personalForm.dispatchEvent(new Event("saved"));
        });
    });

    phoneForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (!phoneForm.reportValidity()) return;
        submitForm(phoneForm, async () => {
            const result = await portal.api("/api/farmers/v2/me/phone/", {
                method: "POST",
                body: JSON.stringify({
                    phone_number: phoneForm.elements.phone_number.value.trim(),
                    current_password: phoneForm.elements.current_password.value,
                }),
            });
            if (!result.ok) return setResult(phoneForm, failure(result), false);
            portal.clearTokens();
            location.href = `${loginUrl}?phone_changed=1`;
        });
    });

    passwordForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (!passwordForm.reportValidity()) return;
        const e = passwordForm.elements;
        if (e.new_password.value !== e.confirm_password.value) {
            return setResult(passwordForm, "The new passwords do not match.", false);
        }
        submitForm(passwordForm, async () => {
            const result = await portal.api("/api/farmers/v2/me/password/", {
                method: "POST",
                body: JSON.stringify({current_password: e.current_password.value, new_password: e.new_password.value}),
            });
            if (!result.ok) return setResult(passwordForm, failure(result), false);
            // The old tokens stop working once the password changes.
            if (result.data && result.data.access && result.data.refresh) {
                portal.saveTokens(result.data);
            }
            passwordForm.dispatchEvent(new Event("saved"));
        });
    });

    cropForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (!cropForm.reportValidity() || !activeFarm) return;
        submitForm(cropForm, async () => {
            const e = cropForm.elements;
            const body = {
                farm_id: activeFarm.farm_id,
                crop_type_id: Number(e.crop_type_id.value),
                title: e.title.value.trim(),
                available_stock_kg: "0",
                price_per_kg: "0",
                is_active: false,
            };
            if (e.batch_number.value.trim()) body.batch_number = e.batch_number.value.trim();
            const result = await portal.api("/api/farmers/listings/", {method: "POST", body: JSON.stringify(body)});
            if (!result.ok) return setResult(cropForm, failure(result), false);
            cropDialog.close();
            await reloadFarmData();
        });
    });

    calendarForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (!calendarForm.reportValidity() || !activeListing) return;
        const e = calendarForm.elements;
        const body = {};
        CALENDAR_DATES.forEach((field) => { body[field] = e[field].value || null; });
        body.packing_duration_days = e.packing_duration_days.value === "" ? null : Number(e.packing_duration_days.value);
        body.expected_quantity_kg = e.expected_quantity_kg.value === "" ? null : e.expected_quantity_kg.value;
        body.crop_stage = e.crop_stage.value || null;
        if (!CALENDAR_DATES.some((field) => body[field]) && !body.crop_stage) {
            return setResult(calendarForm, "Enter at least one date or a crop stage.", false);
        }
        for (const stage of ["land_preparation", "planting", "harvesting"]) {
            const start = body[`${stage}_start`];
            const end = body[`${stage}_end`];
            if (start && end && start > end) {
                return setResult(calendarForm, "An end date cannot be before its start date.", false);
            }
        }
        submitForm(calendarForm, async () => {
            const result = await portal.api(`/api/farmers/listings/${activeListing.listing_id}/calendar/`, {
                method: "PATCH",
                body: JSON.stringify(body),
            });
            if (!result.ok) return setResult(calendarForm, failure(result), false);
            calendarDialog.close();
            await reloadFarmData();
        });
    });

    function previewFile(input) {
        const box = input.closest("label").querySelector("[data-photo-preview]");
        if (!box) return;
        const file = input.files[0];
        if (!file) {
            box.hidden = true;
            return;
        }
        const problem = portal.checkImage(file);
        box.hidden = false;
        box.querySelector("img").src = URL.createObjectURL(file);
        box.querySelector("small").textContent = problem ? `${file.name}: ${problem}` : `${file.name} (${(file.size / 1048576).toFixed(1)} MB)`;
        input.setCustomValidity(problem);
    }
    document.querySelectorAll("[data-photo-preview]").forEach((box) => {
        const input = box.closest("label").querySelector("input[type=file]");
        input.addEventListener("change", () => previewFile(input));
    });

    // Farm size hint and limits (0.1 to 1000 hectares), same as registration.
    function checkFarmSize() {
        const unit = farmForm.elements.farm_size_unit.value;
        const hint = farmForm.querySelector("[data-size-hint]");
        const limit = (ha) => (ha * 10000 / SQUARE_METERS[unit]).toLocaleString("en-US", {maximumFractionDigits: 2});
        const text = `Allowed: ${limit(0.1)} to ${limit(1000)} ${SIZE_NAMES[unit]}.`;
        const raw = farmForm.elements.farm_size.value;
        let problem = "";
        if (raw !== "") {
            const ha = Math.round((Number(raw) * SQUARE_METERS[unit]) / 100) / 100;
            if (!Number.isFinite(ha) || ha < 0.1 || ha > 1000) problem = text;
        }
        farmForm.elements.farm_size.setCustomValidity(problem);
        hint.textContent = problem || text;
        hint.className = `field-hint ${problem ? "error" : ""}`;
    }
    farmForm.elements.farm_size.addEventListener("input", checkFarmSize);
    farmForm.elements.farm_size_unit.addEventListener("change", checkFarmSize);
    checkFarmSize();

    let postalPromise = null;
    function loadPostalCodes() {
        if (!postalPromise) {
            postalPromise = fetch(farmDialog.dataset.postalUrl)
                .then((response) => (response.ok ? response.json() : {zips: {}}))
                .then((data) => data.zips || {})
                .catch(() => {
                    postalPromise = null;
                    return {};
                });
        }
        return postalPromise;
    }
    const farmPicker = farmDialog.querySelector(".region3-picker");
    let postalTicket = 0;
    farmPicker.addEventListener("region3-locality", async (event) => {
        const ticket = ++postalTicket;
        const postal = farmForm.elements.farm_postal_code;
        const {city, code} = event.detail;
        const zips = await loadPostalCodes();
        if (ticket !== postalTicket) return;
        const zip = code ? zips[code] || "" : "";
        postal.value = zip;
        postal.readOnly = Boolean(zip);
        postal.placeholder = zip || (city ? "Enter the 4-digit postal code" : "Set from the map or city");
    });

    document.getElementById("add-farm").addEventListener("click", () => {
        setResult(farmForm, "", true);
        farmDialog.showModal();
        // The map is created while the dialog is hidden, so ask it to re-measure.
        setTimeout(() => window.dispatchEvent(new Event("resize")), 50);
    });

    farmForm.addEventListener("submit", (event) => {
        event.preventDefault();
        const e = farmForm.elements;
        if (!e.farm_gps_coordinates.value) {
            return setResult(farmForm, 'You have not clicked "Confirm pin" for your farm yet. Place the pin on the map and click "Confirm pin" to save the GPS coordinates.', false);
        }
        if (!farmForm.reportValidity()) return;
        const photo = e.farm_photo.files[0];
        submitForm(farmForm, async () => {
            setResult(farmForm, "Adding farm...", true);
            const result = await portal.api("/api/farmers/v2/farms/", {
                method: "POST",
                body: JSON.stringify({
                    farm_name: e.farm_name.value.trim(),
                    farm_size: e.farm_size.value,
                    farm_size_unit: e.farm_size_unit.value,
                    house_number: e.farm_house_number.value.trim(),
                    street: e.farm_street.value.trim(),
                    barangay: e.farm_barangay.value,
                    municipality_city: e.farm_municipality_city.value,
                    province: e.farm_province.value,
                    postal_code: e.farm_postal_code.value.trim(),
                    gps_coordinates: e.farm_gps_coordinates.value,
                }),
            });
            if (!result.ok) return setResult(farmForm, failure(result), false);
            if (photo) {
                try {
                    const token = await portal.uploadImage(photo, "farm_photo");
                    await portal.api(`/api/farmers/v2/farms/${result.data.farm_id}/photo/`, {
                        method: "PUT",
                        body: JSON.stringify({upload_token: token}),
                    });
                } catch (error) {
                    showBanner("The farm was added, but its photo could not be uploaded. Add it from the farm card.");
                }
            }
            // Reloading gives the map picker a clean state for the next farm.
            location.hash = "farms";
            location.reload();
        });
    });

    let photosListing = null;
    async function renderGallery() {
        const gallery = document.getElementById("photos-gallery");
        const result = await portal.api(`/api/farmers/v2/crops/${photosListing.crop_id}/stage-photos/`);
        gallery.replaceChildren();
        if (!result.ok) return gallery.append(node("p", "Could not load photos.", "empty"));
        if (!result.data.length) return gallery.append(node("p", "No growth photos yet.", "empty"));
        const groups = {};
        result.data.forEach((photo) => {
            (groups[photo.stage] = groups[photo.stage] || {label: photo.stage_label, photos: []}).photos.push(photo);
        });
        Object.values(groups).forEach((group) => {
            const section = node("div", null, "photo-group");
            section.append(node("h3", `${group.label} (${group.photos.length}/10)`));
            const grid = node("div", null, "photo-grid");
            group.photos.forEach((photo) => {
                const item = node("div", null, "photo-item");
                const image = node("img");
                if (photo.photo_url) image.src = photo.photo_url;
                image.alt = `${group.label} photo`;
                image.loading = "lazy";
                item.append(
                    image,
                    node("p", formatDate(photo.taken_on)),
                    ...(photo.caption ? [node("p", photo.caption, "muted")] : []),
                    actionButton("Delete", "secondary small danger", async () => {
                        if (!window.confirm("Delete this photo?")) return;
                        const gone = await portal.api(
                            `/api/farmers/v2/crops/${photosListing.crop_id}/stage-photos/${photo.photo_id}/`,
                            {method: "DELETE"});
                        if (!gone.ok) return setResult(photosForm, failure(gone), false);
                        await renderGallery();
                    }),
                );
                grid.append(item);
            });
            section.append(grid);
            gallery.append(section);
        });
    }

    function openPhotosDialog(listing) {
        photosListing = listing;
        photosForm.reset();
        photosForm.querySelector("[data-photo-preview]").hidden = true;
        photosForm.elements.taken_on.max = new Date().toLocaleDateString("en-CA");
        photosForm.elements.taken_on.value = photosForm.elements.taken_on.max;
        setResult(photosForm, "", true);
        document.getElementById("photos-title").textContent = `Growth photos: ${listing.crop_name || listing.title || "Crop"}`;
        document.getElementById("photos-gallery").replaceChildren(node("p", "Loading photos...", "muted"));
        photosDialog.showModal();
        renderGallery();
    }

    photosForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (!photosForm.reportValidity() || !photosListing) return;
        const e = photosForm.elements;
        const file = e.photo.files[0];
        submitForm(photosForm, async () => {
            setResult(photosForm, "Uploading...", true);
            try {
                const token = await portal.uploadImage(file, "stage_photo");
                const result = await portal.api(`/api/farmers/v2/crops/${photosListing.crop_id}/stage-photos/`, {
                    method: "POST",
                    body: JSON.stringify({
                        upload_token: token,
                        stage: e.stage.value,
                        taken_on: e.taken_on.value,
                        caption: e.caption.value.trim(),
                    }),
                });
                if (!result.ok) return setResult(photosForm, failure(result), false);
            } catch (error) {
                return setResult(photosForm, error.message || "The photo could not be uploaded.", false);
            }
            const stage = e.stage.value;
            e.photo.value = "";
            e.caption.value = "";
            photosForm.querySelector("[data-photo-preview]").hidden = true;
            setResult(photosForm, "Photo added.", true);
            e.stage.value = stage;
            await renderGallery();
        });
    });

    document.querySelectorAll("[data-editable]").forEach((panel) => {
        const form = panel.querySelector("[data-edit-mode]");
        const view = panel.querySelector("[data-view-mode]");
        const edit = panel.querySelector("[data-edit]");
        const toggle = (editing) => {
            form.hidden = !editing;
            view.hidden = editing;
            edit.hidden = editing;
            if (!editing) {
                form.reset();
                setResult(form, "", true);
                if (form === personalForm && profile) fillPersonalForm();
            }
        };
        edit.addEventListener("click", () => toggle(true));
        panel.querySelector("[data-cancel]").addEventListener("click", () => toggle(false));
        form.addEventListener("saved", () => toggle(false));
    });

    document.querySelectorAll("[data-close]").forEach((button) => {
        button.addEventListener("click", () => button.closest("dialog").close());
    });

    async function load() {
        if (!portal.hasSession()) return leave();
        const me = await portal.api("/api/farmers/me/");
        if (me.status === 401 || me.status === 403) return leave();
        if (!me.ok) throw new Error("profile");
        profile = me.data;
        renderHome();
        renderProfile();
        fillPersonalForm();
        showView();
        await reloadFarmData();
    }

    ["signout", "signout-profile"].forEach((id) => {
        document.getElementById(id).addEventListener("click", async () => {
            await portal.logout();
            location.href = loginUrl;
        });
    });
    window.addEventListener("hashchange", showView);
    showView();
    load().catch(() => {
        banner.textContent = "Could not load your dashboard. Check your connection and refresh the page.";
        banner.hidden = false;
    });
})();

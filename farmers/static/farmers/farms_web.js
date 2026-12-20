(() => {
    "use strict";
    // The Farmer's Farms page (UI refresh ticket 10). Each Farm lists its
    // Crops; a Crop card shows the stock and a "For sale" part with its
    // Listings (price per kg, Listed or Hidden, who delivers), each edited in
    // place. Rarely used actions sit under "More". What the page says comes
    // from farm_crops.js; the "For sale" checks from listing_sale.js.
    // dashboard_web.js calls farmsPage.start(profile) once the profile loads.
    const API = "/api/farmers";
    const crops = window.farmCrops;
    const sale = window.listingSale;
    const look = window.fthLook;
    const format = window.fthFormat;
    // The banner, form results and busy forms are farmer_page.js's.
    const {say, failure, setResult, busy} = window.farmerPage;
    const farmList = document.getElementById("farm-list");
    const farmEmpty = document.getElementById("farm-empty");
    const photoInput = document.getElementById("photo-input");
    const farmDialog = document.getElementById("farm-dialog");
    const farmForm = document.getElementById("farm-form");
    const farmEditDialog = document.getElementById("farm-edit-dialog");
    const farmEditForm = document.getElementById("farm-edit-form");
    const cropDialog = document.getElementById("crop-dialog");
    const cropForm = document.getElementById("crop-form");
    const calendarDialog = document.getElementById("calendar-dialog");
    const calendarForm = document.getElementById("calendar-form");
    const photosDialog = document.getElementById("photos-dialog");
    const photosForm = document.getElementById("photos-form");
    const expensesDialog = document.getElementById("expenses-dialog");
    const expenseForm = document.getElementById("expense-form");
    const expensesList = document.getElementById("expenses-list");
    const expensesResult = document.getElementById("expenses-result");
    const expensesRetry = document.getElementById("expenses-retry");
    const markupForm = document.getElementById("markup-form");
    // The calendar's dates. Its old "delivery date" is not asked any more
    // (the glossary's Pickup Date is set per Order), so it is never sent.
    const CALENDAR_DATES = [
        "land_preparation_start", "land_preparation_end",
        "planting_start", "planting_end",
        "harvesting_start", "harvesting_end",
    ];
    const SIZE_NAMES = {hectare: "hectares", square_meter: "square meters", square_yard: "square yards"};
    const state = {profile: null, farms: [], listings: [], calendars: {}, pricing: {}, cropTypes: null, saved: null};
    let menuCount = 0;

    function node(tag, text, className) {
        const element = document.createElement(tag);
        if (text !== undefined && text !== null) element.textContent = text;
        if (className) element.className = className;
        return element;
    }
    function button(text, className, handler, iconName) {
        const element = node("button", null, className);
        element.type = "button";
        if (iconName) element.append(look.icon(iconName));
        element.append(node("span", text));
        element.addEventListener("click", handler);
        return element;
    }
    // Visible to screen readers only, e.g. which crop an "Edit" is for.
    const hidden = (text) => node("span", text, "fth-sr-only");

    // Today in the Philippines, whatever the device's zone (code review S3).
    const localDate = () => format.today();

    // ---- "More": a small menu of the rarely used actions ----
    const openMenus = new Set();
    function closeMenus(except) {
        openMenus.forEach((menu) => { if (menu !== except) menu.close(); });
    }
    document.addEventListener("click", (event) => {
        openMenus.forEach((menu) => { if (!menu.wrap.contains(event.target)) menu.close(); });
    });
    // items: [{label, icon, run, danger}]
    function moreMenu(forWhat, items) {
        const wrap = node("div", null, "farms-more");
        const toggle = node("button", null, "fth-btn farms-more-button");
        toggle.type = "button";
        toggle.append(look.icon("ellipsis"), node("span", "More"), hidden(` for ${forWhat}`));
        const panel = node("div", null, "farms-more-panel");
        panel.id = `farms-more-${++menuCount}`;
        panel.hidden = true;
        toggle.setAttribute("aria-expanded", "false");
        toggle.setAttribute("aria-controls", panel.id);
        const menu = {
            wrap,
            close() {
                panel.hidden = true;
                toggle.setAttribute("aria-expanded", "false");
                openMenus.delete(menu);
            },
        };
        toggle.addEventListener("click", () => {
            if (!panel.hidden) return menu.close();
            closeMenus(menu);
            panel.hidden = false;
            toggle.setAttribute("aria-expanded", "true");
            openMenus.add(menu);
        });
        wrap.addEventListener("keydown", (event) => {
            if (event.key !== "Escape" || panel.hidden) return;
            menu.close();
            toggle.focus();
        });
        items.forEach((item) => {
            panel.append(button(item.label, `farms-more-item${item.danger ? " is-danger" : ""}`, () => {
                menu.close();
                item.run();
            }, item.icon));
        });
        wrap.append(toggle, panel);
        return wrap;
    }

    function thumb(url, label, iconName) {
        if (url) {
            const image = node("img", null, "farms-thumb");
            image.src = url;
            image.alt = label;
            image.loading = "lazy";
            return image;
        }
        const empty = node("div", null, "farms-thumb is-empty");
        empty.append(look.icon(iconName));
        return empty;
    }

    // ---- Photos: choose, upload, remove ----
    function pickFile() {
        return new Promise((resolve) => {
            photoInput.value = "";
            photoInput.onchange = () => resolve(photoInput.files[0] || null);
            photoInput.click();
        });
    }
    async function changePhoto(url, purpose) {
        const file = await pickFile();
        if (!file) return;
        const problem = portal.checkImage(file);
        if (problem) return say(problem);
        try {
            const token = await portal.uploadImage(file, purpose);
            const result = await portal.api(url, {method: "PUT", body: JSON.stringify({upload_token: token})});
            if (!result.ok) return say(failure(result));
            await reload();
        } catch (error) {
            say(error.message || "The photo could not be uploaded.");
        }
    }
    async function removePhoto(url, title, message) {
        const yes = await look.confirm({title, message, confirmLabel: "Remove photo", cancelLabel: "Keep it", tone: "danger"});
        if (!yes) return;
        const result = await portal.api(url, {method: "DELETE"});
        if (!result.ok) return say(failure(result));
        await reload();
    }

    // ---- A Listing: shown, then edited in place ----
    function listingRow(listing, crop) {
        const row = node("li", null, "farms-listing");
        const view = node("div", null, "farms-listing-view");
        const facts = node("p", null, "farms-listing-facts");
        const price = Number(listing.price_per_kg) > 0;
        facts.append(
            node("span", price ? `${window.fthFormat.money(listing.price_per_kg)} per kg` : "No price yet", "farms-price"),
            node("span", listing.is_active ? "Listed" : "Hidden", `fth-badge ${listing.is_active ? "tone-done" : "tone-ended"}`),
            node("span", listing.farmer_delivers ? "You deliver" : "A Mover delivers", "farms-delivers"),
        );
        const main = node("div", null, "farms-listing-main");
        main.append(node("strong", listing.title || crop.name, "farms-listing-title"), facts);
        const edit = button(price ? "Edit" : "Set price", "fth-btn", () => openEdit(), "pencil");
        edit.append(hidden(` ${listing.title || crop.name}`));
        view.append(main, edit);
        row.append(view);

        const hint = crops.suggestion(state.pricing[listing.listing_id]);
        if (hint.price && Number(hint.price) !== Number(listing.price_per_kg)) {
            const line = node("p", null, "farms-suggest");
            line.append(node("span", hint.line), button(`Use ${window.fthFormat.money(hint.price)}`, "fth-btn is-quiet", () => openEdit(hint.price)));
            row.append(line);
        }
        if (hint.reference) row.append(node("p", hint.reference, "farms-reference"));
        const note = node("p", "", "farms-saved");
        note.setAttribute("role", "status");
        if (state.saved === listing.listing_id) {
            state.saved = null;
            note.textContent = sale.savedNote(listing, state.calendars[listing.listing_id]);
        }
        row.append(note);

        const form = saleForm(listing, crop, hint, () => {
            form.hidden = true;
            view.hidden = false;
            edit.focus();
        });
        form.hidden = true;
        row.append(form);
        function openEdit(price) {
            form.fill(price);
            view.hidden = true;
            form.hidden = false;
            note.textContent = "";
        }
        return row;
    }

    // The "For sale" form: the name Buyers see, the Crop's stock, the price
    // per kg, Listed or Hidden and who delivers. Only changed fields are
    // sent (listing_sale.js); errors show next to their field.
    function saleForm(listing, crop, hint, close) {
        const id = (name) => `sale-${listing.listing_id}-${name}`;
        const form = node("form", null, "farms-sale-form");
        form.noValidate = true;
        const inputs = {};
        const errors = {};
        function field(name, labelText, hintText) {
            const label = node("label", null, "fth-field");
            label.htmlFor = id(name);
            label.append(node("span", labelText));
            const input = document.createElement("input");
            input.id = id(name);
            input.name = name;
            input.type = "text";
            input.autocomplete = "off";
            if (name !== "title") input.setAttribute("inputmode", "decimal");
            const error = node("span", "", "fth-error");
            error.id = `${input.id}-error`;
            error.setAttribute("aria-live", "polite");
            input.setAttribute("aria-describedby", error.id);
            label.append(input);
            if (hintText) label.append(node("span", hintText, "fth-hint"));
            label.append(error);
            inputs[name] = input;
            errors[name] = {input, error};
            return label;
        }
        const fields = node("div", null, "farms-sale-fields");
        fields.append(
            field("title", "Name Buyers see"),
            field("available_stock_kg", "Stock (kg)", crop.listings.length > 1 ? "Shared by this crop's Listings." : ""),
            field("price_per_kg", "Price per kg (₱)"),
        );
        form.append(fields);
        if (hint.line) {
            const line = node("p", hint.price ? null : hint.line, "farms-suggest");
            if (hint.price) {
                line.append(node("span", hint.line));
                line.append(button(`Use ${window.fthFormat.money(hint.price)}`, "fth-btn is-quiet", () => {
                    inputs.price_per_kg.value = hint.price;
                    inputs.price_per_kg.focus();
                }));
            }
            form.append(line);
        }
        if (hint.reference) form.append(node("p", hint.reference, "farms-reference"));
        const listedLabel = node("label", null, "farms-check");
        const listed = document.createElement("input");
        listed.type = "checkbox";
        listed.name = "is_active";
        listedLabel.append(listed, node("span", "Listed: Buyers can see and order it"));
        form.append(listedLabel);

        const who = node("fieldset", null, "farms-who");
        who.append(node("legend", "Delivered Orders"));
        const radios = {};
        [["mover", "A Mover carries them"], ["farmer", "I deliver them myself"]].forEach(([value, text]) => {
            const label = node("label", null, "farms-check");
            const radio = document.createElement("input");
            radio.type = "radio";
            radio.name = `delivers-${listing.listing_id}`;
            radio.value = value;
            radios[value] = radio;
            label.append(radio, node("span", text));
            who.append(label);
        });
        who.append(node("p", "If you deliver, you carry the Order to the Buyer and earn its Delivery Fee.", "fth-hint"));
        form.append(who);

        const status = node("p", "", "farms-saved");
        status.setAttribute("role", "status");
        const save = node("button", "Save", "fth-btn is-primary");
        save.type = "submit";
        const cancel = button("Cancel", "fth-btn", () => {
            showErrors({});
            close();
        });
        const actions = node("div", null, "fth-actions");
        actions.append(save, cancel);
        form.append(actions, status);

        form.fill = (price) => {
            inputs.title.value = listing.title || "";
            inputs.available_stock_kg.value = String(Number(listing.available_stock_kg) || 0);
            inputs.price_per_kg.value = price || (Number(listing.price_per_kg) ? Number(listing.price_per_kg).toFixed(2) : "");
            listed.checked = Boolean(listing.is_active);
            radios.farmer.checked = Boolean(listing.farmer_delivers);
            radios.mover.checked = !listing.farmer_delivers;
            status.textContent = "";
            (price ? inputs.price_per_kg : inputs.title).focus();
        };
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
            const {errors: found, body} = sale.check({
                title: inputs.title.value,
                stock: inputs.available_stock_kg.value,
                price: inputs.price_per_kg.value,
                listed: listed.checked,
                delivers: radios.farmer.checked,
            }, listing);
            showErrors(found);
            if (!body) return;
            if (!Object.keys(body).length) {
                status.textContent = "Nothing to save: no changes.";
                return;
            }
            save.disabled = true;
            let result;
            try {
                result = await portal.api(`${API}/listings/${listing.listing_id}/`, {method: "PATCH", body: JSON.stringify(body)});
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
            state.saved = listing.listing_id;
            try {
                await reload();
            } catch (error) {
                status.textContent = "Saved. Refresh the page to see the change.";
            }
        });
        return form;
    }

    // ---- A Crop card ----
    function cropCard(crop) {
        const listing = crop.listings[0];
        const calendar = state.calendars[listing.listing_id];
        const rows = crops.calendarRows(calendar);
        const card = node("article", null, "farms-crop");
        const head = node("header", null, "farms-crop-head");
        const names = node("div", null, "farms-crop-names");
        names.append(node("h3", crop.name));
        if (crop.batch) names.append(node("p", `Batch ${crop.batch}`, "farms-sub"));
        names.append(node("p", crops.stock(crop), "farms-stock"));
        // Freshness is an estimate, so it comes with its wording (capstone ticket 01).
        if (crop.freshness) names.append(node("p", crops.freshness(crop), `farms-fresh is-${crop.freshness.level}`), node("p", window.fthFormat.FRESHNESS_NOTE, "farms-sub"));
        const cropPhoto = `${API}/v2/crops/${crop.crop_id}/photo/`;
        const items = [
            {label: rows.length ? "Edit crop calendar" : "Add crop calendar", icon: "calendar", run: () => openCalendar(listing, calendar)},
            {label: "Operating expenses", icon: "receipt", run: () => openExpenses(listing)},
            {label: "Growth photos", icon: "image", run: () => openPhotos(crop)},
            {label: crop.image_url ? "Change crop photo" : "Add crop photo", icon: "camera", run: () => changePhoto(cropPhoto, "crop_photo")},
        ];
        if (crop.image_url) {
            items.push({
                label: "Remove crop photo", icon: "trash-2", danger: true,
                run: () => removePhoto(cropPhoto, `Remove the photo of ${crop.name}?`, "Buyers will see no photo for this crop until you add one."),
            });
        }
        head.append(thumb(crop.image_url, `${crop.name} photo`, "sprout"), names, moreMenu(crop.name, items));
        card.append(head);

        if (rows.length) {
            const list = node("dl", null, "farms-calendar");
            rows.forEach(([label, value]) => {
                const cell = node("div");
                cell.append(node("dt", label), node("dd", value));
                list.append(cell);
            });
            card.append(list);
        } else {
            const none = node("p", null, "farms-calendar-none");
            none.append(node("span", "No crop calendar yet."),
                button("Add crop calendar", "fth-btn is-quiet", () => openCalendar(listing, calendar), "calendar"));
            card.append(none);
        }

        const forSale = node("section", null, "farms-sale");
        forSale.append(node("h4", "For sale"));
        const listings = node("ul", null, "farms-listings");
        crop.listings.forEach((item) => listings.append(listingRow(item, crop)));
        forSale.append(listings);
        card.append(forSale);
        return card;
    }

    // ---- A Farm card ----
    function farmCard(farm, index) {
        const name = farm.farm_name || `Farm ${index + 1}`;
        const card = node("article", null, "fth-card farms-farm");
        const head = node("header", null, "farms-farm-head");
        const text = node("div", null, "farms-farm-names");
        text.append(node("h2", name));
        const size = crops.area(farm.farm_size_hectares, state.profile && state.profile.preferred_area_unit);
        text.append(node("p", [size || "Size not set", crops.place(farm.address)].filter(Boolean).join(" · "), "farms-sub"));
        const farmPhoto = `${API}/v2/farms/${farm.farm_id}/photo/`;
        const items = [
            {label: "Edit farm", icon: "pencil", run: () => openFarmEdit(farm, name)},
            {label: farm.photo_url ? "Change farm photo" : "Add farm photo", icon: "camera", run: () => changePhoto(farmPhoto, "farm_photo")},
        ];
        if (farm.photo_url) {
            items.push({
                label: "Remove farm photo", icon: "trash-2", danger: true,
                run: () => removePhoto(farmPhoto, `Remove the photo of ${name}?`, "Buyers will see no photo for this farm until you add one."),
            });
        }
        const actions = node("div", null, "farms-farm-actions");
        actions.append(button("Add crop", "fth-btn is-primary", () => openAddCrop(farm), "plus"), moreMenu(name, items));
        head.append(thumb(farm.photo_url, `${name} photo`, "tractor"), text, actions);
        card.append(head);

        const list = node("div", null, "farms-crops");
        const farmCrops = crops.group(state.listings.filter((listing) => listing.farm_id === farm.farm_id));
        if (!farmCrops.length) {
            list.append(node("p", "No crops on this farm yet. Add a crop to put it on sale.", "farms-none"));
        }
        farmCrops.forEach((crop) => list.append(cropCard(crop)));
        card.append(list);
        return card;
    }

    function render() {
        closeMenus();
        farmList.replaceChildren(...state.farms.map(farmCard));
        farmEmpty.hidden = state.farms.length > 0;
    }

    function validPricing(data, listingId) {
        const amount = (value) => typeof value === "string" && /^\d+\.\d{2}$/.test(value);
        if (!data || data.listing_id !== listingId || !amount(data.markup_per_kg)) return false;
        if (data.unavailable_reason === "no_expenses" || data.unavailable_reason === "missing_quantity") {
            return data.suggested_price_per_kg === null;
        }
        return data.unavailable_reason === null && amount(data.suggested_price_per_kg);
    }
    async function loadPricing(listingId) {
        try {
            const result = await portal.api(`${API}/listings/${listingId}/pricing/`);
            state.pricing[listingId] = result.ok && validPricing(result.data, listingId) ? result.data : null;
        } catch (error) {
            state.pricing[listingId] = null;
        }
        return state.pricing[listingId];
    }

    async function reload() {
        const [farms, listings] = await Promise.all([portal.api(`${API}/farms/`), portal.api(`${API}/listings/`)]);
        if (!farms.ok || !listings.ok) throw new Error("data");
        state.farms = farms.data;
        state.listings = listings.data;
        const calendars = await Promise.all(listings.data.map((listing) =>
            portal.api(`${API}/listings/${listing.listing_id}/calendar/`).catch(() => null)));
        state.calendars = {};
        state.pricing = {};
        listings.data.forEach((listing, index) => {
            if (calendars[index] && calendars[index].ok) state.calendars[listing.listing_id] = calendars[index].data;
        });
        await Promise.all(listings.data.map((listing) => loadPricing(listing.listing_id)));
        render();
    }

    // ---- Add crop: straight to its stock, price and Listed ----
    let addingTo = null;
    async function loadCropTypes() {
        if (state.cropTypes) return state.cropTypes;
        const result = await portal.api(`${API}/crop-types/`);
        state.cropTypes = result.ok ? result.data : [];
        return state.cropTypes;
    }
    async function openAddCrop(farm) {
        addingTo = farm;
        cropForm.reset();
        setResult(cropForm, "", true);
        ["title", "available_stock_kg", "price_per_kg"].forEach((name) => fieldError(cropForm, name, ""));
        const select = cropForm.elements.crop_type_id;
        const types = await loadCropTypes();
        select.replaceChildren(...crops.cropTypeGroups(types).map((group) => {
            const options = node("optgroup");
            options.label = group.label;
            options.append(...group.types.map((type) => {
                const option = node("option", type.crop_name);
                option.value = type.crop_type_id;
                return option;
            }));
            return options;
        }));
        showCropTypeReference();
        if (!types.length) setResult(cropForm, "No crop types are available yet. Please contact Farm to Home.", false);
        document.getElementById("crop-dialog-farm").textContent = farm.farm_name || "your farm";
        cropDialog.showModal();
    }
    // The chosen crop type's latest Reference Price (capstone ticket 33), so
    // the Farmer sees it while setting a price before the Listing exists.
    function showCropTypeReference() {
        const chosen = cropForm.elements.crop_type_id.value;
        const type = (state.cropTypes || []).find((item) => String(item.crop_type_id) === chosen);
        const shown = cropForm.querySelector("[data-crop-reference]");
        shown.textContent = crops.reference(type && type.reference_price);
        shown.hidden = !shown.textContent;
    }
    cropForm.elements.crop_type_id.addEventListener("change", showCropTypeReference);
    function fieldError(form, name, message) {
        const error = form.querySelector(`[data-error-for="${name}"]`);
        error.textContent = message;
        const input = form.elements[name];
        if (message) input.setAttribute("aria-invalid", "true");
        else input.removeAttribute("aria-invalid");
    }
    cropForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (!addingTo) return;
        const e = cropForm.elements;
        const {errors, body} = sale.check({
            title: e.title.value,
            stock: e.available_stock_kg.value,
            price: e.price_per_kg.value,
            listed: e.is_active.checked,
        }, {title: "", available_stock_kg: "0", price_per_kg: "0", is_active: false});
        ["title", "available_stock_kg", "price_per_kg"].forEach((name) => fieldError(cropForm, name, errors[name] || ""));
        if (!body) return;
        busy(cropForm, async () => {
            const sent = {
                farm_id: addingTo.farm_id,
                crop_type_id: Number(e.crop_type_id.value),
                title: e.title.value.trim(),
                available_stock_kg: e.available_stock_kg.value.trim(),
                price_per_kg: e.price_per_kg.value.trim(),
                is_active: e.is_active.checked,
            };
            if (e.batch_number.value.trim()) sent.batch_number = e.batch_number.value.trim();
            const result = await portal.api(`${API}/listings/`, {method: "POST", body: JSON.stringify(sent)});
            if (!result.ok) return setResult(cropForm, failure(result), false);
            cropDialog.close();
            state.saved = result.data && result.data.listing_id;
            await reload();
        });
    });

    // ---- Edit farm: name and size ----
    let editingFarm = null;
    function openFarmEdit(farm, name) {
        editingFarm = farm;
        farmEditForm.reset();
        setResult(farmEditForm, "", true);
        document.getElementById("farm-edit-title").textContent = `Edit ${name}`;
        const unit = crops.SQUARE_METERS[state.profile && state.profile.preferred_area_unit] ? state.profile.preferred_area_unit : "hectare";
        const e = farmEditForm.elements;
        e.farm_name.value = farm.farm_name || "";
        e.farm_size_unit.value = unit;
        const value = (Number(farm.farm_size_hectares) * 10000) / crops.SQUARE_METERS[unit];
        e.farm_size.value = value > 0 ? String(Math.round(value * 100) / 100) : "";
        checkSize(farmEditForm);
        farmEditDialog.showModal();
    }
    farmEditForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (!editingFarm || !checkSize(farmEditForm) || !farmEditForm.reportValidity()) return;
        const e = farmEditForm.elements;
        const hectares = (Number(e.farm_size.value) * crops.SQUARE_METERS[e.farm_size_unit.value]) / 10000;
        busy(farmEditForm, async () => {
            const result = await portal.api(`${API}/farms/${editingFarm.farm_id}/`, {
                method: "PATCH",
                body: JSON.stringify({farm_name: e.farm_name.value.trim(), farm_size_hectares: hectares.toFixed(2)}),
            });
            if (!result.ok) return setResult(farmEditForm, failure(result), false);
            farmEditDialog.close();
            await reload();
        });
    });

    // Farm size limits (0.1 to 1000 hectares), as at registration. Returns
    // whether the size is fine.
    function checkSize(form) {
        const e = form.elements;
        const unit = e.farm_size_unit.value || "hectare";
        const hint = form.querySelector("[data-size-hint]");
        const limit = (ha) => format.number(ha * 10000 / crops.SQUARE_METERS[unit]);
        const text = `Between ${limit(0.1)} and ${limit(1000)} ${SIZE_NAMES[unit]}.`;
        const raw = e.farm_size.value;
        let problem = "";
        if (raw !== "") {
            const ha = Math.round((Number(raw) * crops.SQUARE_METERS[unit]) / 100) / 100;
            if (!Number.isFinite(ha) || ha < 0.1 || ha > 1000) problem = text;
        }
        e.farm_size.setCustomValidity(problem);
        hint.textContent = problem || text;
        hint.className = problem ? "fth-error" : "fth-hint";
        return !problem;
    }
    [farmForm, farmEditForm].forEach((form) => {
        form.elements.farm_size.addEventListener("input", () => checkSize(form));
        form.elements.farm_size_unit.addEventListener("change", () => checkSize(form));
    });

    // ---- Crop calendar ----
    let calendarListing = null;
    function openCalendar(listing, calendar) {
        calendarListing = listing;
        calendarForm.reset();
        setResult(calendarForm, "", true);
        document.getElementById("calendar-title").textContent = `Crop calendar: ${listing.crop_name || listing.title}`;
        if (calendar) {
            [...CALENDAR_DATES, "packing_duration_days", "expected_quantity_kg", "crop_stage"].forEach((name) => {
                calendarForm.elements[name].value = calendar[name] ?? "";
            });
        }
        calendarDialog.showModal();
        showRegionalCalendar(listing);
    }
    // The crop type's typical seasons beside the dates (capstone ticket 08).
    async function showRegionalCalendar(listing) {
        const box = document.getElementById("calendar-reference");
        box.hidden = true;
        box.replaceChildren();
        if (!listing.crop_type_id) return;
        const result = await portal.api(`${API}/crop-types/${listing.crop_type_id}/calendar/`).catch(() => null);
        if (calendarListing !== listing || !result || !result.ok) return;
        const lines = crops.regionalLines(result.data);
        if (!lines.length) return;
        box.append(node("h3", "Usual seasons in Central Luzon"));
        lines.forEach((line, index) => box.append(node("p", line, index === lines.length - 1 ? "farms-sub" : null)));
        box.hidden = false;
    }
    calendarForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (!calendarListing || !calendarForm.reportValidity()) return;
        const e = calendarForm.elements;
        const body = {};
        CALENDAR_DATES.forEach((name) => { body[name] = e[name].value || null; });
        body.packing_duration_days = e.packing_duration_days.value === "" ? null : Number(e.packing_duration_days.value);
        body.expected_quantity_kg = e.expected_quantity_kg.value === "" ? null : e.expected_quantity_kg.value;
        body.crop_stage = e.crop_stage.value || null;
        if (!CALENDAR_DATES.some((name) => body[name]) && !body.crop_stage) {
            return setResult(calendarForm, "Enter at least one date or a Crop Stage.", false);
        }
        for (const stage of ["land_preparation", "planting", "harvesting"]) {
            const start = body[`${stage}_start`];
            const end = body[`${stage}_end`];
            if (start && end && start > end) return setResult(calendarForm, "An end date can't be before its start date.", false);
        }
        busy(calendarForm, async () => {
            const result = await portal.api(`${API}/listings/${calendarListing.listing_id}/calendar/`, {method: "PATCH", body: JSON.stringify(body)});
            if (!result.ok) return setResult(calendarForm, failure(result), false);
            calendarDialog.close();
            await reload();
        });
    });

    // ---- Operating expenses and the markup ----
    let expenseListing = null;
    let editingExpense = null;
    let expensesBusy = false;
    function expenseMessage(message, ok) {
        expensesResult.textContent = message;
        expensesResult.className = `form-result ${ok ? "ok" : "error"}`;
    }
    function setExpenseBusy(value) {
        expensesBusy = value;
        expensesDialog.querySelectorAll("button, input").forEach((element) => { element.disabled = value; });
    }
    function resetExpenseForm(expense = null) {
        editingExpense = expense;
        expenseForm.reset();
        const e = expenseForm.elements;
        e.tag.value = expense ? expense.tag : "";
        e.amount.value = expense ? expense.amount : "";
        e.expense_date.value = expense ? (expense.expense_date || "") : localDate();
        e.expense_date.required = !expense || Boolean(expense.expense_date);
        document.getElementById("expense-date-hint").hidden = !expense || Boolean(expense.expense_date);
        document.getElementById("expense-form-title").textContent = expense ? "Edit expense" : "Add an expense";
        document.getElementById("expense-save").textContent = expense ? "Save changes" : "Add expense";
        document.getElementById("expense-cancel").hidden = !expense;
    }
    const expenseUrl = () => `${API}/listings/${expenseListing.listing_id}/expenses/`;
    // The suggested price and markup at the foot of the dialog.
    function showPricing() {
        const pricing = state.pricing[expenseListing.listing_id];
        const line = document.getElementById("pricing-line");
        const input = markupForm.elements.markup_per_kg;
        if (!pricing) line.textContent = "Suggested price unavailable: refresh the page to retry.";
        else if (pricing.unavailable_reason === "no_expenses") line.textContent = "Add an expense above to get a suggested price.";
        else line.textContent = crops.suggestion(pricing).line;
        input.value = pricing ? pricing.markup_per_kg : "";
        input.disabled = !pricing;
        markupForm.querySelector("button").disabled = !pricing;
    }
    async function loadExpenses(savedMessage = "") {
        expensesRetry.hidden = true;
        let result;
        try {
            result = await portal.api(expenseUrl());
        } catch (error) {
            result = null;
        }
        if (!result || !result.ok || !Array.isArray(result.data)) {
            state.pricing[expenseListing.listing_id] = null;
            render();
            showPricing();
            expensesList.replaceChildren();
            expensesRetry.hidden = false;
            const detail = !result ? "check your connection and retry." : (result.ok ? "the server sent something unexpected." : failure(result));
            expenseMessage(`${savedMessage}Could not load expenses: ${detail}`, false);
            return false;
        }
        expensesList.replaceChildren();
        if (!result.data.length) expensesList.append(node("p", "No expenses yet.", "farms-none"));
        result.data.forEach((expense) => {
            const item = node("div", null, "farms-expense");
            const details = node("div");
            details.append(
                node("strong", expense.tag),
                node("span", `${window.fthFormat.money(expense.amount)} · ${expense.expense_date ? window.fthFormat.date(expense.expense_date) : "Date not recorded"}`, "farms-sub"),
            );
            const actions = node("div", null, "fth-actions");
            actions.append(
                button("Edit", "fth-btn", () => {
                    resetExpenseForm(expense);
                    expenseMessage("", true);
                    expenseForm.elements.tag.focus();
                }, "pencil"),
                button("Delete", "fth-btn is-danger", () => deleteExpense(expense), "trash-2"),
            );
            item.append(details, actions);
            expensesList.append(item);
        });
        await loadPricing(expenseListing.listing_id);
        render();
        showPricing();
        if (!state.pricing[expenseListing.listing_id]) {
            expenseMessage(`${savedMessage}Could not refresh the suggested price. Refresh the page to retry.`, false);
            return false;
        }
        return true;
    }
    async function openExpenses(listing) {
        expenseListing = listing;
        resetExpenseForm();
        expenseMessage("", true);
        document.getElementById("markup-result").textContent = "";
        document.getElementById("expenses-title").textContent = `Operating expenses: ${listing.crop_name || listing.title || "Crop"}`;
        expensesList.replaceChildren(node("p", "Loading expenses…", "farms-sub"));
        showPricing();
        expensesDialog.showModal();
        setExpenseBusy(true);
        await loadExpenses();
        setExpenseBusy(false);
    }
    async function deleteExpense(expense) {
        const yes = await look.confirm({
            title: `Delete the expense "${expense.tag}"?`,
            message: `${window.fthFormat.money(expense.amount)} is taken off this crop's costs, which changes its suggested price. It can't be undone.`,
            confirmLabel: "Delete expense", cancelLabel: "Keep it", tone: "danger",
        });
        if (!yes) return;
        setExpenseBusy(true);
        try {
            const result = await portal.api(`${expenseUrl()}${expense.expense_id}/`, {method: "DELETE"});
            if (!result.ok) return expenseMessage(failure(result), false);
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
        if (!expenseListing || !expenseForm.reportValidity()) return;
        const e = expenseForm.elements;
        const body = {tag: e.tag.value.trim(), amount: e.amount.value, expense_date: e.expense_date.value || null};
        if (!body.tag) return expenseMessage("Enter what the expense was for.", false);
        const url = editingExpense ? `${expenseUrl()}${editingExpense.expense_id}/` : expenseUrl();
        setExpenseBusy(true);
        try {
            const result = await portal.api(url, {method: editingExpense ? "PATCH" : "POST", body: JSON.stringify(body)});
            if (!result.ok) return expenseMessage(failure(result), false);
            resetExpenseForm();
            if (await loadExpenses("Expense saved. ")) expenseMessage("Expense saved.", true);
        } catch (error) {
            expenseMessage("Could not save the expense. Check your connection and try again.", false);
        } finally {
            setExpenseBusy(false);
        }
    });
    markupForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!expenseListing) return;
        const result = document.getElementById("markup-result");
        const input = markupForm.elements.markup_per_kg;
        const value = input.value.trim();
        if (!/^\d+(?:\.\d{1,2})?$/.test(value)) {
            result.textContent = "Enter a markup of 0 or more, with at most two decimal places.";
            result.className = "form-result error";
            return;
        }
        setExpenseBusy(true);
        try {
            const saved = await portal.api(`${API}/listings/${expenseListing.listing_id}/pricing/`, {method: "PATCH", body: JSON.stringify({markup_per_kg: value})});
            if (!saved.ok) {
                result.textContent = failure(saved);
                result.className = "form-result error";
                return;
            }
            state.pricing[expenseListing.listing_id] = validPricing(saved.data, expenseListing.listing_id) ? saved.data : null;
            render();
            showPricing();
            result.textContent = state.pricing[expenseListing.listing_id]
                ? "Markup saved. Your price per kg is unchanged until you use the suggestion."
                : "Markup saved, but the suggested price could not be read. Refresh the page.";
            result.className = `form-result ${state.pricing[expenseListing.listing_id] ? "ok" : "error"}`;
        } catch (error) {
            result.textContent = "Could not save the markup. Check your connection and try again.";
            result.className = "form-result error";
        } finally {
            setExpenseBusy(false);
            showPricing();
        }
    });

    // ---- Growth photos ----
    let photosCrop = null;
    async function renderGallery() {
        const gallery = document.getElementById("photos-gallery");
        const result = await portal.api(`${API}/v2/crops/${photosCrop.crop_id}/stage-photos/`);
        gallery.replaceChildren();
        if (!result.ok) return gallery.append(node("p", "Could not load the photos.", "farms-none"));
        if (!result.data.length) return gallery.append(node("p", "No growth photos yet.", "farms-none"));
        const groups = {};
        result.data.forEach((photo) => {
            (groups[photo.stage] = groups[photo.stage] || {label: photo.stage_label, photos: []}).photos.push(photo);
        });
        Object.values(groups).forEach((group) => {
            const section = node("section", null, "farms-photo-group");
            section.append(node("h3", `${group.label} (${group.photos.length} of 10)`));
            const grid = node("div", null, "farms-photo-grid");
            group.photos.forEach((photo) => {
                const item = node("figure", null, "farms-photo");
                const image = node("img");
                if (photo.photo_url) image.src = photo.photo_url;
                image.alt = `${group.label} photo${photo.caption ? `: ${photo.caption}` : ""}`;
                image.loading = "lazy";
                const caption = node("figcaption");
                caption.append(node("span", window.fthFormat.date(photo.taken_on)));
                if (photo.caption) caption.append(node("span", photo.caption, "farms-sub"));
                item.append(image, caption, button("Delete", "fth-btn is-danger", async () => {
                    const yes = await look.confirm({
                        title: `Delete this ${group.label.toLowerCase()} photo of ${photosCrop.name}?`,
                        message: "Buyers will no longer see it. It can't be undone.",
                        confirmLabel: "Delete photo", cancelLabel: "Keep it", tone: "danger",
                    });
                    if (!yes) return;
                    const gone = await portal.api(`${API}/v2/crops/${photosCrop.crop_id}/stage-photos/${photo.photo_id}/`, {method: "DELETE"});
                    if (!gone.ok) return setResult(photosForm, failure(gone), false);
                    await renderGallery();
                }, "trash-2"));
                grid.append(item);
            });
            section.append(grid);
            gallery.append(section);
        });
    }
    function openPhotos(crop) {
        photosCrop = crop;
        photosForm.reset();
        photosForm.querySelector("[data-photo-preview]").hidden = true;
        photosForm.elements.taken_on.max = localDate();
        photosForm.elements.taken_on.value = photosForm.elements.taken_on.max;
        setResult(photosForm, "", true);
        document.getElementById("photos-title").textContent = `Growth photos: ${crop.name}`;
        document.getElementById("photos-gallery").replaceChildren(node("p", "Loading photos…", "farms-sub"));
        photosDialog.showModal();
        return renderGallery();
    }
    photosForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (!photosCrop || !photosForm.reportValidity()) return;
        const e = photosForm.elements;
        const file = e.photo.files[0];
        busy(photosForm, async () => {
            setResult(photosForm, "Uploading…", true);
            try {
                const token = await portal.uploadImage(file, "stage_photo");
                const result = await portal.api(`${API}/v2/crops/${photosCrop.crop_id}/stage-photos/`, {
                    method: "POST",
                    body: JSON.stringify({upload_token: token, stage: e.stage.value, taken_on: e.taken_on.value, caption: e.caption.value.trim()}),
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

    // ---- Add a farm (with its map pin) ----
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
    let postalTicket = 0;
    farmDialog.querySelector(".region3-picker").addEventListener("region3-locality", async (event) => {
        const ticket = ++postalTicket;
        const postal = farmForm.elements.farm_postal_code;
        const {city, code} = event.detail;
        const zips = await loadPostalCodes();
        if (ticket !== postalTicket) return;
        const zip = code ? zips[code] || "" : "";
        postal.value = zip;
        postal.readOnly = Boolean(zip);
        postal.placeholder = zip || (city ? "Enter the 4-digit postal code" : "");
    });
    document.getElementById("add-farm").addEventListener("click", () => {
        setResult(farmForm, "", true);
        checkSize(farmForm);
        farmDialog.showModal();
        // The map was drawn while the dialog was hidden, so ask it to re-measure.
        setTimeout(() => window.dispatchEvent(new Event("resize")), 50);
    });
    farmForm.addEventListener("submit", (event) => {
        event.preventDefault();
        const e = farmForm.elements;
        if (!e.farm_gps_coordinates.value) {
            return setResult(farmForm, "Place the pin on the map and tap “Confirm pin” first.", false);
        }
        if (!farmForm.reportValidity()) return;
        const photo = e.farm_photo.files[0];
        busy(farmForm, async () => {
            setResult(farmForm, "Adding the farm…", true);
            const result = await portal.api(`${API}/v2/farms/`, {
                method: "POST",
                body: JSON.stringify({
                    farm_name: e.farm_name.value.trim(),
                    farm_size: e.farm_size.value,
                    farm_size_unit: e.farm_size_unit.value,
                    house_number: e.farm_house_number.value.trim(),
                    street: e.farm_street_address.value.trim(),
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
                    await portal.api(`${API}/v2/farms/${result.data.farm_id}/photo/`, {method: "PUT", body: JSON.stringify({upload_token: token})});
                } catch (error) {
                    say("The farm was added, but its photo could not be uploaded. Add it from the farm's More menu.");
                }
            }
            // Reloading gives the map picker a clean state for the next farm.
            location.hash = "farms";
            location.reload();
        });
    });

    // A chosen photo shows a preview and any problem with it.
    function previewFile(input) {
        const box = input.closest("label").querySelector("[data-photo-preview]");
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
    [farmForm.elements.farm_photo, photosForm.elements.photo].forEach((input) => {
        input.addEventListener("change", () => previewFile(input));
    });

    window.farmsPage = {
        // Draws the Farms page for this Farmer (their profile from me/).
        start(profile) {
            state.profile = profile;
            return reload().catch(() => say("Could not load your farms. Check your connection and refresh the page."));
        },
    };
})();

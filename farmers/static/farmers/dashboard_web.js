(() => {
    "use strict";

    const SQUARE_METERS = {hectare: 10000, square_meter: 1, square_yard: 0.83612736};
    const UNIT_NAMES = {hectare: "ha", square_meter: "m²", square_yard: "sq yd"};
    const VIEWS = ["home", "farms", "profile"];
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
    }

    function renderHome() {
        document.getElementById("greeting-name").textContent = profile.first_name || profile.username || "Farmer";
        document.getElementById("verified-tick").hidden = profile.is_verified !== 1;
    }

    const state = {farms: [], listings: [], calendars: {}, cropTypes: null};

    function formatDate(value) {
        if (!value) return "Not set";
        return new Date(`${value}T00:00:00`).toLocaleDateString("en-US", {month: "short", day: "numeric", year: "numeric"});
    }

    function formatRange(start, end) {
        if (!start && !end) return "Not set";
        if (start && end && start !== end) return `${formatDate(start)} – ${formatDate(end)}`;
        return formatDate(start || end);
    }

    function hasCalendar(calendar) {
        return Boolean(calendar) && CALENDAR_DATES.some((field) => calendar[field]);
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
        card.append(head);

        const calendar = state.calendars[listing.listing_id];
        const calendarSet = hasCalendar(calendar);
        if (calendarSet) {
            card.append(calendarSummary(calendar));
        } else {
            card.append(node("p", "No crop calendar yet.", "muted"));
        }
        const row = node("div", null, "button-row");
        row.append(
            actionButton(calendarSet ? "Edit calendar" : "Add calendar", calendarSet ? "secondary small" : "primary small",
                () => openCalendarDialog(listing, calendar)),
            actionButton(listing.image_url ? "Change crop photo" : "Add crop photo", "secondary small",
                () => changePhoto(`/api/farmers/v2/crops/${listing.crop_id}/photo/`, "crop_photo")),
            actionButton("Growth photos", "secondary small", () => openPhotosDialog(listing)),
        );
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
            [...CALENDAR_DATES, "packing_duration_days", "expected_quantity_kg"].forEach((field) => {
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
        const calendars = await Promise.all(listings.data.map((listing) =>
            portal.api(`/api/farmers/listings/${listing.listing_id}/calendar/`)));
        state.calendars = {};
        listings.data.forEach((listing, index) => {
            if (calendars[index].ok) state.calendars[listing.listing_id] = calendars[index].data;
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
        if (!CALENDAR_DATES.some((field) => body[field])) {
            return setResult(calendarForm, "Enter at least one date.", false);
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

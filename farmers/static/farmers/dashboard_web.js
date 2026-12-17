(() => {
    "use strict";

    // The Farmer dashboard's frame: which panel shows, the Home greeting and
    // the Profile forms. Farms is farms_web.js; Home and Orders orders_web.js.
    const VIEWS = ["home", "farms", "orders", "messages", "notifications", "profile"];
    const loginUrl = document.body.dataset.loginUrl;
    const banner = document.getElementById("banner");
    const personalForm = document.getElementById("personal-form");
    const phoneForm = document.getElementById("phone-form");
    const passwordForm = document.getElementById("password-form");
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

    // The hash names the view; "#orders/<order_id>" is the Orders view with
    // that Order open (orders_web.js opens it).
    let shownView = null;
    function showView() {
        const first = location.hash.slice(1).split("/")[0];
        const name = VIEWS.includes(first) ? first : "home";
        // Switching views clears the last message; opening an Order doesn't.
        if (shownView !== null && shownView !== name) banner.hidden = true;
        shownView = name;
        document.querySelectorAll("[data-panel]").forEach((panel) => {
            panel.hidden = panel.dataset.panel !== name;
        });
        window.fthLook.select(name);
        if (name === "messages") window.messaging.refresh();
    }

    function renderHome() {
        document.getElementById("greeting-name").textContent = profile.first_name || profile.username || "Farmer";
        document.getElementById("verified-tick").hidden = profile.is_verified !== 1;
    }

    function setResult(form, message, ok) {
        const result = form.querySelector("[data-result]");
        result.textContent = message;
        result.className = `form-result ${ok ? "ok" : "error"}`;
    }

    // What the Profile shows comes from profile_view.js (window.farmerProfile).
    function renderProfile() {
        const details = document.getElementById("profile-details");
        details.replaceChildren();
        window.farmerProfile.rows(profile).forEach(([label, value]) => {
            details.append(node("dt", label), node("dd", value));
        });
        document.getElementById("profile-phone").textContent = window.farmerProfile.phone(profile);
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
            // The old tokens stop working once the password changes.
            if (result.data && result.data.access && result.data.refresh) {
                portal.saveTokens(result.data);
            }
            passwordForm.dispatchEvent(new Event("saved"));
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
        await window.farmsPage.start(profile);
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

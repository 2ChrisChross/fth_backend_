(() => {
    "use strict";

    const ACCESS = "fth_access";
    const REFRESH = "fth_refresh";
    let refreshInFlight = null;

    function csrf() {
        const input = document.querySelector("[name=csrfmiddlewaretoken]");
        return input ? input.value : "";
    }

    // An error body as words for the Farmer. A refusal's `code` (a word such
    // as "wrong_role_login") is for the app, so it is left out, as in the
    // Buyer's portal.js (mobile-app-asks ticket 04); a field named "code" has
    // a list of messages, which are kept.
    function flatten(data) {
        if (typeof data === "string") return data;
        if (Array.isArray(data)) return data.map(flatten).join(" ");
        if (data && typeof data === "object") {
            return Object.entries(data)
                .filter(([key, value]) => key !== "code" || typeof value !== "string")
                .map(([, value]) => flatten(value))
                .join(" ");
        }
        return String(data);
    }

    async function request(url, options) {
        const response = await fetch(url, options);
        let data = null;
        try {
            data = await response.json();
        } catch (error) {
            data = null;
        }
        return {ok: response.ok, status: response.status, data};
    }

    function postJson(url, body, token) {
        const headers = {"Content-Type": "application/json"};
        if (token) headers.Authorization = `Bearer ${token}`;
        return request(url, {method: "POST", headers, body: JSON.stringify(body)});
    }

    const portal = {
        flatten,
        postJson,
        saveTokens(tokens) {
            sessionStorage.setItem(ACCESS, tokens.access);
            sessionStorage.setItem(REFRESH, tokens.refresh);
        },
        clearTokens() {
            sessionStorage.removeItem(ACCESS);
            sessionStorage.removeItem(REFRESH);
        },
        hasSession() {
            return Boolean(sessionStorage.getItem(ACCESS) && sessionStorage.getItem(REFRESH));
        },
        async refresh() {
            if (!refreshInFlight) {
                refreshInFlight = (async () => {
                    const refresh = sessionStorage.getItem(REFRESH);
                    if (!refresh) return false;
                    const result = await postJson("/api/farmers/token/refresh/", {refresh});
                    if (!result.ok || !result.data || !result.data.access) return false;
                    sessionStorage.setItem(ACCESS, result.data.access);
                    if (result.data.refresh) sessionStorage.setItem(REFRESH, result.data.refresh);
                    return true;
                })();
            }
            const pending = refreshInFlight;
            try {
                return await pending;
            } finally {
                if (refreshInFlight === pending) refreshInFlight = null;
            }
        },
        // Authenticated call that refreshes the access token once on a 401.
        async api(url, options = {}) {
            const send = (token) => request(url, {
                ...options,
                headers: {
                    "Content-Type": "application/json",
                    ...(options.headers || {}),
                    Authorization: `Bearer ${token}`,
                },
            });
            const token = sessionStorage.getItem(ACCESS);
            let result = await send(token);
            if (result.status === 401) {
                const current = sessionStorage.getItem(ACCESS);
                if ((current && current !== token) || await portal.refresh()) {
                    result = await send(sessionStorage.getItem(ACCESS));
                }
            }
            return result;
        },
        async uploadImage(file, purpose) {
            const slot = await portal.api("/api/farmers/v2/uploads/", {
                method: "POST",
                body: JSON.stringify({purpose, content_type: file.type, size: file.size}),
            });
            if (!slot.ok) throw new Error(flatten(slot.data) || "Could not prepare the upload.");
            const sent = await fetch(slot.data.upload_url, {
                method: "PUT",
                headers: slot.data.upload_headers,
                body: file,
            });
            if (!sent.ok) throw new Error("The photo could not be uploaded. Try again.");
            return slot.data.upload_token;
        },
        checkImage(file) {
            if (!file) return "";
            if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
                return "Choose a JPG, PNG or WebP image.";
            }
            if (file.size > 5 * 1024 * 1024) return "Photos must be 5 MB or smaller.";
            return "";
        },
        async logout() {
            const refresh = sessionStorage.getItem(REFRESH);
            try {
                await portal.api("/api/farmers/logout/", {method: "POST", body: JSON.stringify({refresh})});
            } catch (error) {
                // Tokens are cleared locally either way.
            }
            portal.clearTokens();
        },
    };

    document.querySelectorAll("[data-toggle-password]").forEach((toggle) => {
        toggle.addEventListener("click", () => {
            const input = toggle.parentElement.querySelector("input");
            const show = input.type === "password";
            input.type = show ? "text" : "password";
            toggle.textContent = show ? "Hide" : "Show";
            toggle.setAttribute("aria-pressed", String(show));
        });
    });

    window.portal = portal;
})();

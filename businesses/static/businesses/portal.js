(() => {
    "use strict";
    // Shared by the buyer and movers portals: <body data-api="/api/movers"
    // data-storage="fth_movers"> selects the API and the session keys.
    const config = document.body?.dataset || {};
    const API = config.api || "/api/businesses";
    const STORAGE = config.storage || "fth_buyer";
    const ACCESS = `${STORAGE}_access`;
    const REFRESH = `${STORAGE}_refresh`;
    let pendingRefresh = null;
    // An error body as words for the person. A refusal's `code` (a word such
    // as "over_weight") is for the app, so it is left out; a field named
    // "code" has a list of messages, which are kept.
    const flatten = (data) => typeof data === "object" && data !== null
        ? Object.entries(data).filter(([key, value]) => key !== "code" || typeof value !== "string").map(([, value]) => flatten(value)).join(" ")
        : String(data || "");
    async function request(url, options = {}) {
        const response = await fetch(url, options);
        const text = await response.text();
        let data = null;
        if (text) {
            try { data = JSON.parse(text); }
            catch { data = {detail: `Server returned HTTP ${response.status}.`}; }
        }
        return {ok: response.ok, status: response.status, data};
    }
    const portal = {
        API,
        flatten,
        postJson(url, body) { return request(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}); },
        saveTokens(tokens) { sessionStorage.setItem(ACCESS, tokens.access); sessionStorage.setItem(REFRESH, tokens.refresh); },
        clearTokens() { sessionStorage.removeItem(ACCESS); sessionStorage.removeItem(REFRESH); },
        hasSession() { return Boolean(sessionStorage.getItem(ACCESS) && sessionStorage.getItem(REFRESH)); },
        async refresh() {
            if (!pendingRefresh) pendingRefresh = (async () => {
                const token = sessionStorage.getItem(REFRESH);
                if (!token) return false;
                const response = await portal.postJson(`${API}/token/refresh/`, {refresh: token});
                if (!response.ok || !response.data?.access) return false;
                portal.saveTokens(response.data);
                return true;
            })();
            const current = pendingRefresh;
            try { return await current; }
            finally { if (pendingRefresh === current) pendingRefresh = null; }
        },
        async api(url, options = {}) {
            const send = (token) => request(url, {...options, headers: {"Content-Type": "application/json", ...(options.headers || {}), Authorization: `Bearer ${token}`}});
            const token = sessionStorage.getItem(ACCESS);
            let response = await send(token);
            if (response.status === 401) {
                const current = sessionStorage.getItem(ACCESS);
                if ((current && current !== token) || await portal.refresh()) response = await send(sessionStorage.getItem(ACCESS));
            }
            return response;
        },
        async logout() {
            const refresh = sessionStorage.getItem(REFRESH);
            try { return await portal.api(`${API}/logout/`, {method: "POST", body: JSON.stringify({refresh})}); }
            finally { portal.clearTokens(); }
        },
    };
    window.portal = portal;
})();

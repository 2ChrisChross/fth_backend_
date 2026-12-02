(() => {
    "use strict";

    const card = document.querySelector(".auth-card");
    const loginForm = document.getElementById("login-form");
    const verifyForm = document.getElementById("verify-form");
    let credentials = null;

    function show(form, message, ok) {
        const result = form.querySelector("[data-result]");
        result.textContent = message;
        result.className = `form-result ${ok ? "ok" : "error"}`;
    }

    function busy(form, state) {
        form.querySelectorAll("button").forEach((button) => {
            button.disabled = state;
        });
    }

    async function signIn(form) {
        const result = await portal.postJson(card.dataset.loginUrl, credentials);
        if (result.ok) {
            portal.saveTokens(result.data);
            location.href = card.dataset.dashboardUrl;
            return true;
        }
        if (result.status === 403 && /verification/i.test((result.data || {}).detail || "")) {
            loginForm.hidden = true;
            verifyForm.hidden = false;
            show(verifyForm, "", true);
            return false;
        }
        const detail = result.status === 429
            ? "Too many attempts. Wait a moment and try again."
            : portal.flatten(result.data) || "Could not sign in.";
        show(form, detail, false);
        return false;
    }

    loginForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const username = loginForm.elements.username.value.trim();
        const password = loginForm.elements.password.value;
        if (!username || !password) return show(loginForm, "Enter your username and password.", false);
        credentials = {username, password};
        busy(loginForm, true);
        show(loginForm, "Signing in...", true);
        try {
            await signIn(loginForm);
        } catch (error) {
            show(loginForm, "Something went wrong reaching the server. Try again.", false);
        } finally {
            busy(loginForm, false);
        }
    });

    verifyForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const phone = verifyForm.elements.phone_number.value.trim();
        const code = verifyForm.elements.verification_code.value.trim();
        if (!phone || !code) return show(verifyForm, "Enter your phone number and verification code.", false);
        busy(verifyForm, true);
        show(verifyForm, "Verifying...", true);
        try {
            const result = await portal.postJson(card.dataset.verifyUrl, {phone_number: phone, verification_code: code});
            if (!result.ok) {
                show(verifyForm, portal.flatten(result.data) || "Could not verify the code.", false);
            } else if (!result.data.valid) {
                show(verifyForm, result.data.detail || "That code is invalid or has expired. Check the code and the phone number you registered with.", false);
            } else {
                await signIn(verifyForm);
            }
        } catch (error) {
            show(verifyForm, "Something went wrong reaching the server. Try again.", false);
        } finally {
            busy(verifyForm, false);
        }
    });

    verifyForm.querySelector("[data-back]").addEventListener("click", () => {
        verifyForm.hidden = true;
        loginForm.hidden = false;
        credentials = null;
    });

    if (portal.hasSession()) location.href = card.dataset.dashboardUrl;
    if (new URLSearchParams(location.search).get("phone_changed") === "1") {
        show(loginForm, "Phone number updated. Staff will verify it and mail you a new code; sign in with it to continue.", true);
    }
    if (new URLSearchParams(location.search).get("registered") === "1") {
        show(loginForm, "Registration submitted. Staff will review your documents and mail you a verification code. Sign in once you have it.", true);
    }
})();

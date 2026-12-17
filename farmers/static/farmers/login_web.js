// Farmer sign-in (farmers/login.html): Sign in, and under "Trouble signing
// in?" the Verification Code form. An unverified Farmer who signs in is taken
// straight to that form; after verifying, they are signed in.
(() => {
    "use strict";

    const card = document.querySelector(".fth-auth-card");
    const loginForm = document.getElementById("login-form");
    const verifyForm = document.getElementById("verify-form");
    const trouble = document.querySelector(".fth-trouble");
    const verifyOption = verifyForm.closest("details");
    const notice = loginForm.querySelector("[data-notice]");
    let credentials = null;

    function show(form, message, tone) {
        const result = form.querySelector("[data-result]");
        result.textContent = message;
        result.className = `fth-result${message ? ` is-${tone}` : ""}`;
    }

    function busy(form, state) {
        form.querySelectorAll("button[type=submit]").forEach((button) => {
            button.disabled = state;
        });
    }

    function openVerify(message) {
        trouble.open = true;
        verifyOption.open = true;
        show(verifyForm, message, "error");
        verifyForm.elements.phone_number.focus();
    }

    async function signIn(form) {
        const result = await portal.postJson(card.dataset.loginUrl, credentials);
        if (result.ok) {
            portal.saveTokens(result.data);
            location.href = card.dataset.dashboardUrl;
            return true;
        }
        if (result.status === 403 && /verification/i.test((result.data || {}).detail || "")) {
            show(loginForm, "", "ok");
            openVerify("Your Account is not Verified yet. Enter the Verification Code from our letter.");
            return false;
        }
        const detail = result.status === 429
            ? "Too many attempts. Wait a moment and try again."
            : portal.flatten(result.data) || "Could not sign in.";
        show(form, detail, "error");
        return false;
    }

    loginForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const username = loginForm.elements.username.value.trim();
        const password = loginForm.elements.password.value;
        if (!username || !password) return show(loginForm, "Enter your username and password.", "error");
        credentials = {username, password};
        busy(loginForm, true);
        show(loginForm, "Signing in…", "busy");
        try {
            await signIn(loginForm);
        } catch (error) {
            show(loginForm, "Could not reach Farm to Home. Check your connection and try again.", "error");
        } finally {
            busy(loginForm, false);
        }
    });

    verifyForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const phone = verifyForm.elements.phone_number.value.trim();
        const code = verifyForm.elements.verification_code.value.trim();
        if (!phone || !code) return show(verifyForm, "Enter your mobile number and Verification Code.", "error");
        busy(verifyForm, true);
        show(verifyForm, "Checking your code…", "busy");
        try {
            const result = await portal.postJson(card.dataset.verifyUrl, {phone_number: phone, verification_code: code});
            if (!result.ok) {
                show(verifyForm, portal.flatten(result.data) || "Could not check the code.", "error");
            } else if (!result.data.valid) {
                show(verifyForm, result.data.detail || "That code is wrong or has expired. Check the code and the mobile number you registered with.", "error");
            } else if (credentials) {
                await signIn(verifyForm);
            } else {
                verifyForm.reset();
                show(verifyForm, "", "ok");
                verifyOption.open = false;
                trouble.open = false;
                show(loginForm, "Your Account is Verified. Sign in with your username and password.", "ok");
                loginForm.elements.username.focus();
            }
        } catch (error) {
            show(verifyForm, "Could not reach Farm to Home. Check your connection and try again.", "error");
        } finally {
            busy(verifyForm, false);
        }
    });

    function showNotice(message) {
        notice.textContent = message;
        notice.className = "fth-result is-ok";
    }
    if (portal.hasSession()) location.href = card.dataset.dashboardUrl;
    const query = new URLSearchParams(location.search);
    if (query.get("phone_changed") === "1") {
        showNotice("Mobile number changed. Our team will check it and post you a new Verification Code. Enter it here once it arrives.");
    }
    if (query.get("registered") === "1") {
        showNotice("Registration sent. Our team will check your documents and post you a Verification Code. Sign in once it arrives.");
    }
})();

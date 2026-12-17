// Buyer and Mover sign-in (shared/_sign_in_form.html and
// shared/_account_recovery.html): Sign in, and under "Trouble signing in?"
// verify a code, ask for a new code, or send the documents again. Each form
// shows its result right under its fields.
(() => {
    "use strict";
    const login = document.getElementById("login");
    const verify = document.getElementById("verify");
    const requestCode = document.getElementById("request-code");
    const reapply = document.getElementById("reapply");
    const trouble = document.querySelector(".fth-trouble");
    // <body data-api=... data-home=...> lets the movers portal reuse this file.
    const API = portal.API;
    const HOME = document.body.dataset.home || "/users/frontend_access/businesses/dashboard/";
    const fileCount = reapply.querySelectorAll("[data-doc-type]").length;
    const MAX_BYTES = 10 * 1024 * 1024;

    function show(form, message, tone = "error") {
        const result = form.querySelector("[data-result]");
        result.textContent = message;
        result.className = `fth-result${message ? ` is-${tone}` : ""}`;
    }
    function notice(message) {
        const line = login.querySelector("[data-notice]");
        line.textContent = message;
        line.className = "fth-result is-ok";
    }
    // Close a recovery option and say on the sign-in form what happened.
    function done(form, message) {
        form.reset();
        show(form, "");
        form.closest("details").open = false;
        trouble.open = false;
        notice(message);
        login.elements.username.focus();
    }
    async function run(form, operation) {
        if (!form.reportValidity()) return;
        const button = form.querySelector("[type=submit]");
        button.disabled = true;
        try { await operation(); }
        catch (error) { show(form, error.message || "Could not reach Farm to Home. Check your connection and try again."); }
        finally { button.disabled = false; }
    }
    login.addEventListener("submit", (event) => {
        event.preventDefault();
        run(login, async () => {
            show(login, "Signing in…", "busy");
            const response = await portal.postJson(`${API}/login/`, {username: login.elements.username.value.trim(), password: login.elements.password.value});
            if (response.status === 429) throw new Error("Too many attempts. Wait a moment and try again.");
            // The server refuses an Account that is not Verified yet, or that
            // belongs to another portal, with one message on purpose.
            if (response.status === 403) throw new Error(`${portal.flatten(response.data)} If you registered recently, your Account may not be Verified yet: see “Trouble signing in?” below.`);
            if (!response.ok) throw new Error(portal.flatten(response.data) || "Sign in failed.");
            portal.saveTokens(response.data);
            location.href = HOME;
        });
    });
    verify.addEventListener("submit", (event) => {
        event.preventDefault();
        run(verify, async () => {
            show(verify, "Checking your code…", "busy");
            const response = await portal.postJson(`${API}/verify-code/`, {phone_number: verify.elements.phone_number.value.trim(), verification_code: verify.elements.verification_code.value.trim()});
            if (!response.ok || !response.data.valid) throw new Error(portal.flatten(response.data?.detail || (response.ok ? "" : response.data)) || "That code is wrong or has expired. Check the code and the mobile number you registered with.");
            done(verify, "Your Account is Verified. Sign in with your username and password.");
        });
    });
    // Attached at load time: the form must work without verifying a code first.
    requestCode.addEventListener("submit", (event) => {
        event.preventDefault();
        run(requestCode, async () => {
            show(requestCode, "Sending…", "busy");
            const response = await portal.postJson(`${API}/code-requests/`, {username: requestCode.elements.username.value.trim(), password: requestCode.elements.password.value});
            if (!response.ok) throw new Error(portal.flatten(response.data) || "Could not send your request.");
            done(requestCode, "Thank you. If your Account can get a new code, our team will look at it and post you one.");
        });
    });
    reapply.addEventListener("submit", (event) => {
        event.preventDefault();
        run(reapply, async () => {
            const inputs = [...reapply.querySelectorAll("[data-doc-type]")];
            if (inputs.some((input) => !input.files[0] || !input.accept.split(",").includes(input.files[0].type) || input.files[0].size > MAX_BYTES)) throw new Error(`Choose all ${fileCount} documents as JPG, PNG or PDF files, each up to 10 MB.`);
            show(reapply, "Preparing your documents…", "busy");
            const slots = await portal.postJson(`${API}/v2/register/upload-urls/`, {files: inputs.map((input) => ({doc_type: input.dataset.docType, content_type: input.files[0].type, size: input.files[0].size}))});
            if (!slots.ok) throw new Error(portal.flatten(slots.data));
            for (let i = 0; i < inputs.length; i++) {
                show(reapply, `Uploading document ${i + 1} of ${inputs.length}…`, "busy");
                const slot = slots.data.uploads[i];
                const response = await fetch(slot.upload_url, {method: "PUT", headers: slot.upload_headers, body: inputs[i].files[0]});
                if (!response.ok) throw new Error("A document upload failed. Try again.");
            }
            const response = await portal.postJson(`${API}/v2/reapply/`, {username: reapply.elements.username.value.trim(), password: reapply.elements.password.value, uploads: slots.data.uploads.map((slot) => slot.upload_token)});
            if (!response.ok) throw new Error(portal.flatten(response.data) || "Could not send your documents.");
            done(reapply, "Documents sent. Our team will check them again.");
        });
    });
    if (portal.hasSession()) location.href = HOME;
    if (new URLSearchParams(location.search).get("registered") === "1") notice("Registration sent. Our team will check your documents and post you a Verification Code. Enter it under “Trouble signing in?” once it arrives.");
})();

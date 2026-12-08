(() => {
    "use strict";
    const output = document.getElementById("result");
    const login = document.getElementById("login");
    const verify = document.getElementById("verify");
    const requestCode = document.getElementById("request-code");
    const reapply = document.getElementById("reapply");
    // <body data-api=... data-home=...> lets the logistics portal reuse this file.
    const API = portal.API;
    const HOME = document.body.dataset.home || "/users/frontend_access/businesses/dashboard/";
    const fileCount = reapply.querySelectorAll("[data-doc-type]").length;
    document.querySelectorAll("[data-open]").forEach((button) => button.addEventListener("click", () => {
        const form = document.getElementById(button.dataset.open);
        form.hidden = !form.hidden;
        output.textContent = "";
    }));
    async function run(form, operation) {
        if (!form.reportValidity()) return;
        const button = form.querySelector("[type=submit], button:not([type])");
        button.disabled = true;
        try { await operation(); }
        catch (error) { output.textContent = error.message || "Could not reach the server."; }
        finally { button.disabled = false; }
    }
    login.addEventListener("submit", (event) => {
        event.preventDefault();
        run(login, async () => {
            const response = await portal.postJson(`${API}/login/`, {username: login.elements.username.value.trim(), password: login.elements.password.value});
            if (!response.ok) throw new Error(portal.flatten(response.data) || "Sign in failed.");
            portal.saveTokens(response.data);
            location.href = HOME;
        });
    });
    verify.addEventListener("submit", (event) => {
        event.preventDefault();
        run(verify, async () => {
            const response = await portal.postJson(`${API}/verify-code/`, {phone_number: verify.elements.phone_number.value.trim(), verification_code: verify.elements.verification_code.value.trim()});
            if (!response.ok || !response.data.valid) throw new Error(portal.flatten(response.data) || "Code invalid or expired.");
            output.textContent = "Account verified. Sign in with your username and password.";
            verify.hidden = true;
        });
    });
    // Attached at load time: the form must work without verifying a code first.
    requestCode.addEventListener("submit", (event) => {
        event.preventDefault();
        run(requestCode, async () => {
            const response = await portal.postJson(`${API}/code-requests/`, {username: requestCode.elements.username.value.trim(), password: requestCode.elements.password.value});
            if (!response.ok) throw new Error(portal.flatten(response.data) || "Could not request review.");
            requestCode.reset(); requestCode.hidden = true;
            output.textContent = response.data.detail;
        });
    });
    reapply.addEventListener("submit", (event) => {
        event.preventDefault();
        run(reapply, async () => {
            const inputs = [...reapply.querySelectorAll("[data-doc-type]")];
            if (inputs.some((input) => !input.files[0] || !input.accept.split(",").includes(input.files[0].type) || input.files[0].size > 10 * 1024 * 1024)) throw new Error(`Provide all ${fileCount} documents as JPG, PNG or PDF files, each no larger than 10 MB.`);
            output.textContent = "Preparing uploads...";
            const slots = await portal.postJson(`${API}/v2/register/upload-urls/`, {files: inputs.map((input) => ({doc_type: input.dataset.docType, content_type: input.files[0].type, size: input.files[0].size}))});
            if (!slots.ok) throw new Error(portal.flatten(slots.data));
            for (let i = 0; i < inputs.length; i++) {
                const slot = slots.data.uploads[i];
                const response = await fetch(slot.upload_url, {method: "PUT", headers: slot.upload_headers, body: inputs[i].files[0]});
                if (!response.ok) throw new Error("Document upload failed. Try again.");
            }
            const response = await portal.postJson(`${API}/v2/reapply/`, {username: reapply.elements.username.value.trim(), password: reapply.elements.password.value, uploads: slots.data.uploads.map((slot) => slot.upload_token)});
            if (!response.ok) throw new Error(portal.flatten(response.data) || "Could not reapply.");
            reapply.reset();
            reapply.hidden = true;
            output.textContent = "Replacement documents submitted for review.";
        });
    });
    if (portal.hasSession()) location.href = HOME;
    if (new URLSearchParams(location.search).get("registered") === "1") output.textContent = "Registration submitted. Staff will review your documents and mail a code.";
})();

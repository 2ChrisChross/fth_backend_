// Sign-in and registration pages (UI refresh ticket 16): the show-password
// button of shared/_password_input.html. Loaded by every such page.
(() => {
    "use strict";
    document.querySelectorAll("[data-fth-reveal]").forEach((button) => {
        const input = button.closest(".fth-password").querySelector("input");
        button.addEventListener("click", () => {
            const show = input.type === "password";
            input.type = show ? "text" : "password";
            button.setAttribute("aria-pressed", String(show));
            button.setAttribute("aria-label", show ? "Hide password" : "Show password");
        });
    });
})();

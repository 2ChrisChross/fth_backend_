// The shared look's script (UI refresh ticket 05): window.fthLook.
//
//   fthLook.icon(name, {label})  an <svg> for a Lucide icon from the page's
//                                sprite ({% icon_sprite %}, in the frame)
//   fthLook.confirm(options)     a confirm dialog; resolves true or false
//   fthLook.select(key)          marks the menu item `key` as the current page
//
// How to use them is in docs/ARCHITECTURE.md §14 "The shared look".
(() => {
    "use strict";
    const SVG = "http://www.w3.org/2000/svg";
    let dialogCount = 0;

    function icon(name, {label = "", className = ""} = {}) {
        const svg = document.createElementNS(SVG, "svg");
        svg.setAttribute("class", `fth-icon${className ? ` ${className}` : ""}`);
        svg.setAttribute("focusable", "false");
        if (label) { svg.setAttribute("role", "img"); svg.setAttribute("aria-label", label); }
        else svg.setAttribute("aria-hidden", "true");
        const use = document.createElementNS(SVG, "use");
        use.setAttribute("href", `#fth-i-${name}`);
        svg.append(use);
        return svg;
    }

    const node = (tag, className, text) => {
        const element = document.createElement(tag);
        if (className) element.className = className;
        if (text !== undefined) element.textContent = text;
        return element;
    };

    // Ask before an action. Name the Order in the title and say what happens
    // in the message: confirm({title: "Withdraw Order #12?", message: "This
    // ends it and records a Strike.", confirmLabel: "Withdraw", tone: "danger"}).
    // tone "danger" (the default) gives a red confirm button and starts on
    // Cancel; tone "primary" uses the portal accent and starts on the confirm
    // button. Escape, Cancel or a click outside resolve false.
    function confirm({title, message = "", confirmLabel = "Confirm", cancelLabel = "Cancel", tone = "danger"} = {}) {
        const danger = tone !== "primary";
        const id = `fth-confirm-${++dialogCount}`;
        const dialog = node("dialog", `fth-dialog${danger ? " is-danger" : ""}`);
        dialog.setAttribute("aria-labelledby", `${id}-title`);
        if (message) dialog.setAttribute("aria-describedby", `${id}-body`);
        if (danger) dialog.setAttribute("role", "alertdialog");
        const heading = node("h2", "fth-dialog-title");
        heading.id = `${id}-title`;
        heading.append(icon(danger ? "triangle-alert" : "circle-help"), node("span", "", title));
        dialog.append(heading);
        if (message) { const body = node("p", "fth-dialog-body", message); body.id = `${id}-body`; dialog.append(body); }
        const actions = node("div", "fth-dialog-actions");
        const cancel = node("button", "fth-btn", cancelLabel);
        const ok = node("button", `fth-btn ${danger ? "is-danger-solid" : "is-primary"}`, confirmLabel);
        cancel.type = "button"; ok.type = "button";
        actions.append(cancel, ok);
        dialog.append(actions);
        document.body.append(dialog);
        const opener = document.activeElement;
        return new Promise((resolve) => {
            let answer = false;
            cancel.addEventListener("click", () => dialog.close());
            ok.addEventListener("click", () => { answer = true; dialog.close(); });
            dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
            dialog.addEventListener("close", () => {
                dialog.remove();
                if (opener && opener.isConnected && typeof opener.focus === "function") opener.focus();
                resolve(answer);
            });
            dialog.showModal();
            (danger ? cancel : ok).focus();
        });
    }

    // The page frame: hash portals call select(view) when the view changes;
    // server-rendered pages get the current item from the server instead.
    const frame = () => document.querySelector("[data-fth-frame]");
    function select(key) {
        const root = frame();
        if (!root) return;
        root.querySelectorAll("[data-menu-key]").forEach((link) => {
            if (link.dataset.menuKey === key) link.setAttribute("aria-current", "page");
            else link.removeAttribute("aria-current");
        });
        const more = root.querySelector("[data-fth-more-toggle]");
        if (more) more.classList.toggle("is-current", !!root.querySelector(`[data-fth-more] [data-menu-key="${key}"]`));
        closeMore();
    }
    function closeMore() {
        const root = frame();
        const panel = root && root.querySelector("[data-fth-more]");
        const toggle = root && root.querySelector("[data-fth-more-toggle]");
        if (!panel || panel.hidden) return;
        panel.hidden = true;
        toggle.setAttribute("aria-expanded", "false");
    }
    function wireMore() {
        const root = frame();
        const toggle = root && root.querySelector("[data-fth-more-toggle]");
        const panel = root && root.querySelector("[data-fth-more]");
        if (!toggle || !panel) return;
        toggle.addEventListener("click", (event) => {
            event.stopPropagation();
            const open = panel.hidden;
            panel.hidden = !open;
            toggle.setAttribute("aria-expanded", String(open));
            if (open) { const first = panel.querySelector("a, button"); if (first) first.focus(); }
        });
        panel.addEventListener("click", (event) => { if (event.target.closest("a")) closeMore(); });
        document.addEventListener("click", (event) => { if (!panel.hidden && !panel.contains(event.target)) closeMore(); });
        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && !panel.hidden) { closeMore(); toggle.focus(); }
        });
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", wireMore);
    else wireMore();

    window.fthLook = {icon, confirm, select};
})();

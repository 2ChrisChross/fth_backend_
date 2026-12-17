// Relative dates on the Staff Orders and Money pages (UI refresh ticket 14).
// The server writes <time datetime="…" data-format="dateTime|date">Dec 18,
// 2026, 8:43 PM</time> ({{ value|when }}, dashboard/templatetags/staff_look.py);
// this rewrites it with the shared format helper, so it reads "Today, 8:43 PM"
// or "Thu, Dec 17" like every other portal. The full date stays as a tooltip.
(() => {
    "use strict";

    function relabel(root, format, now) {
        root.querySelectorAll("time[data-format][datetime]").forEach((element) => {
            const kind = element.dataset.format === "date" ? "date" : "dateTime";
            const text = format[kind](element.getAttribute("datetime"), now);
            if (!text) return;
            if (!element.title) element.title = element.textContent.trim();
            element.textContent = text;
        });
    }

    window.fthStaffWhen = {relabel};
    if (typeof document !== "undefined" && window.fthFormat) {
        const start = () => relabel(document, window.fthFormat);
        if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
        else start();
    }
})();

// The Staff dashboard's base script (UI refresh ticket 13): window.fthStaff.
// Loaded by dashboard/base.html on every Staff page, after the shared look.js.
//
// - Tables: each one not already in a scroller is wrapped in one, and every
//   cell gets data-label with its column heading, which staff.css shows above
//   the value when a phone draws the rows as cards. A page can set its own
//   data-label (or data-label="" for none) on a cell.
// - Confirm: a submit button with data-confirm="<title naming the Order>"
//   asks in the shared dialog (fthLook.confirm) before its form is sent.
//   Optional: data-confirm-message (the consequence), data-confirm-label
//   (defaults to the button's text) and data-confirm-tone ("danger", the
//   default, or "primary"). Never use window.confirm().
// - Messages: a [data-staff-dismiss] button removes its message.
(() => {
    "use strict";

    function labelCells(table) {
        const head = table.tHead && table.tHead.rows[0];
        if (!head) return;
        const headings = [];
        for (const th of head.cells) {
            const text = (th.textContent || "").replace(/\s+/g, " ").trim();
            for (let n = 0; n < (th.colSpan || 1); n += 1) headings.push(text);
        }
        for (const body of table.tBodies) {
            for (const row of body.rows) {
                let column = 0;
                for (const td of row.cells) {
                    const span = td.colSpan || 1;
                    const wholeRow = span >= headings.length;
                    if (td.tagName === "TD" && !wholeRow && !td.hasAttribute("data-label")) {
                        td.setAttribute("data-label", headings[column] || "");
                    }
                    column += span;
                }
            }
        }
    }

    function wrapTable(table, document) {
        if (table.closest(".staff-table-scroll, .table-wrap")) return;
        const scroller = document.createElement("div");
        scroller.className = "staff-table-scroll";
        table.parentNode.insertBefore(scroller, table);
        scroller.append(table);
    }

    function wireConfirm(form, look) {
        let confirmed = null;
        form.addEventListener("submit", async (event) => {
            const button = event.submitter;
            if (!button || button.dataset.confirm === undefined) return;
            if (confirmed === button) { confirmed = null; return; }
            event.preventDefault();
            const yes = await look.confirm({
                title: button.dataset.confirm,
                message: button.dataset.confirmMessage || "",
                confirmLabel: button.dataset.confirmLabel || (button.textContent || "").trim() || "Confirm",
                cancelLabel: "Go back",
                tone: button.dataset.confirmTone === "primary" ? "primary" : "danger",
            });
            if (!yes) return;
            confirmed = button;
            form.requestSubmit(button);
        });
    }

    function init(document, look) {
        const main = document.querySelector(".fth-main");
        if (main) {
            main.querySelectorAll("table").forEach((table) => {
                wrapTable(table, document);
                labelCells(table);
            });
        }
        document.querySelectorAll("form").forEach((form) => {
            if (form.querySelector("[data-confirm]")) wireConfirm(form, look);
        });
        document.addEventListener("click", (event) => {
            const dismiss = event.target.closest && event.target.closest("[data-staff-dismiss]");
            if (dismiss) dismiss.closest(".staff-message").remove();
        });
    }

    window.fthStaff = {labelCells, wireConfirm};
    if (typeof document !== "undefined") {
        const start = () => init(document, window.fthLook);
        if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
        else start();
    }
})();

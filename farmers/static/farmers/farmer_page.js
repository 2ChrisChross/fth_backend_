(() => {
    "use strict";
    // What the Farmer's pages share (code review S7): window.farmerPage.
    // dashboard_web.js, farms_web.js and orders_web.js load after it.
    //
    //   farmerPage.say(message, info)    the page banner: what just happened,
    //                                     with × to close it (info: green)
    //   farmerPage.failure(result)        the words for a failed API result
    //   farmerPage.setResult(form, message, ok)  the line under a form
    //   farmerPage.busy(form, work)       runs work() with the form's buttons
    //                                     held, so a double tap sends once
    function node(tag, text, className) {
        const element = document.createElement(tag);
        if (text !== undefined && text !== null) element.textContent = text;
        if (className) element.className = className;
        return element;
    }

    function say(message, info) {
        const banner = document.getElementById("banner");
        banner.classList.toggle("is-info", Boolean(info));
        const close = node("button", "×", "fth-close banner-close");
        close.type = "button";
        close.setAttribute("aria-label", "Close message");
        close.addEventListener("click", () => { banner.hidden = true; });
        banner.replaceChildren(node("span", message), close);
        banner.hidden = false;
        if (typeof window.scrollTo === "function") window.scrollTo({top: 0, behavior: "smooth"});
    }

    function failure(result) {
        return result.status === 429
            ? "Too many attempts. Wait a while and try again."
            : portal.flatten(result.data) || "Could not save your changes.";
    }

    function setResult(form, message, ok) {
        const result = form.querySelector("[data-result]");
        result.textContent = message;
        result.className = `form-result ${ok ? "ok" : "error"}`;
    }

    async function busy(form, work) {
        const buttons = form.querySelectorAll("button");
        buttons.forEach((element) => { element.disabled = true; });
        try {
            await work();
        } catch (error) {
            setResult(form, "Something went wrong reaching the server. Try again.", false);
        } finally {
            buttons.forEach((element) => { element.disabled = false; });
        }
    }

    window.farmerPage = {say, failure, setResult, busy};
})();

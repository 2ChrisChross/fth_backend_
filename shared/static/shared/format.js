// The one place display formats live (UI refresh ticket 05). Every portal and
// the Order wording turn raw API values into text through window.fthFormat.
// Dates and times are shown in Philippine time, whatever the device's zone.
(() => {
    "use strict";
    const ZONE = "Asia/Manila";
    const DAY = 86400000;
    const parts = (instant, options) => Object.fromEntries(
        new Intl.DateTimeFormat("en-US", {timeZone: ZONE, ...options}).formatToParts(instant).map((part) => [part.type, part.value]),
    );
    // The calendar day of a value, as days since 1970-01-01. A plain
    // "YYYY-MM-DD" is already a calendar day; anything else is an instant.
    function dayNumber(value) {
        const plain = typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value);
        if (plain) return Date.UTC(...value.split("-").map((n, i) => Number(n) - (i === 1 ? 1 : 0))) / DAY;
        const p = parts(new Date(value), {year: "numeric", month: "numeric", day: "numeric"});
        return Date.UTC(Number(p.year), Number(p.month) - 1, Number(p.day)) / DAY;
    }

    function date(value, now = Date.now()) {
        if (value === null || value === undefined || value === "") return "";
        const diff = dayNumber(value) - dayNumber(now);
        if (diff === 0) return "Today";
        if (diff === 1) return "Tomorrow";
        if (diff === -1) return "Yesterday";
        const day = new Date(dayNumber(value) * DAY);
        const near = Math.abs(diff) < 7;
        return new Intl.DateTimeFormat("en-US", near
            ? {timeZone: "UTC", weekday: "short", month: "short", day: "numeric"}
            : {timeZone: "UTC", month: "short", day: "numeric", year: "numeric"}).format(day);
    }

    const empty = (value) => value === null || value === undefined || value === "";

    function time(value) {
        if (empty(value)) return "";
        return new Intl.DateTimeFormat("en-US", {timeZone: ZONE, hour: "numeric", minute: "2-digit"}).format(new Date(value)).replace(/[\u202f\u00a0]/g, " ");
    }

    function dateTime(value, now = Date.now()) {
        if (empty(value)) return "";
        return `${date(value, now)}, ${time(value)}`;
    }

    const number = (value, options) => Number(value).toLocaleString("en-US", options);

    function money(value) {
        if (empty(value) || Number.isNaN(Number(value))) return "";
        const amount = number(Math.abs(Number(value)), {minimumFractionDigits: 2, maximumFractionDigits: 2});
        return `${Number(value) < 0 ? "-" : ""}₱${amount}`;
    }

    function weight(value) {
        if (empty(value) || Number.isNaN(Number(value))) return "";
        return `${number(value, {maximumFractionDigits: 2})} kg`;
    }

    // A Philippine mobile number as people write it: "0917 123 4567", from
    // the stored "+639171234567" (ticket 07). Anything else is shown as given.
    function phone(value) {
        if (empty(value)) return "";
        const match = /^(?:\+63|0)(9\d{2})(\d{3})(\d{4})$/.exec(String(value).replace(/[\s-]/g, ""));
        return match ? `0${match[1]} ${match[2]} ${match[3]}` : String(value);
    }

    window.fthFormat = {date, time, dateTime, money, weight, phone};
})();

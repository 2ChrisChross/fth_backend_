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

    // A plain number: "12,000", "2.5", "0.33" (a Farm's size, say).
    function plain(value) {
        if (empty(value) || Number.isNaN(Number(value))) return "";
        return number(value, {maximumFractionDigits: 2});
    }

    // A road distance: "12.5 km", "1,234.57 km".
    function distance(value) {
        const text = plain(value);
        return text ? `${text} km` : "";
    }

    // A road travel time in whole minutes: "45 min", "1 h", "2 h 15 min".
    function duration(minutes) {
        if (empty(minutes) || Number.isNaN(Number(minutes))) return "";
        const hours = Math.floor(Number(minutes) / 60), rest = Number(minutes) % 60;
        return [hours ? `${hours} h` : "", rest || !hours ? `${rest} min` : ""].filter(Boolean).join(" ");
    }

    // Today's calendar day in the Philippines, as the API writes dates
    // ("2026-12-18"): for date inputs' defaults and limits, and for "is the
    // Pickup Date today?", whatever the device's zone.
    function today(now = Date.now()) {
        const p = parts(new Date(now), {year: "numeric", month: "2-digit", day: "2-digit"});
        return `${p.year}-${p.month}-${p.day}`;
    }

    // A heading's date in full: "Friday, December 18".
    function longDate(value = Date.now()) {
        if (empty(value)) return "";
        return new Intl.DateTimeFormat("en-US", {timeZone: ZONE, weekday: "long", month: "long", day: "numeric"}).format(new Date(value));
    }

    // Where an address or area is, from the parts that are set: "12 Rizal
    // St, San Jose, Arayat, Pampanga", or "San Jose, Arayat, Pampanga" with
    // no house number or street (capstone ticket 46). Short: the town and
    // province ("Arayat, Pampanga"), or the barangay when neither is set.
    function place(value, {short = false} = {}) {
        if (!value) return "";
        const join = (keys) => keys.map((key) => String(value[key] ?? "").trim()).filter(Boolean).join(", ");
        if (short) return join(["municipality_city", "province"]) || value.barangay || "";
        return join(["street_address", "barangay", "municipality_city", "province"]);
    }

    // A Philippine mobile number as people write it: "0917 123 4567", from
    // the stored "+639171234567" (ticket 07). Anything else is shown as given.
    function phone(value) {
        if (empty(value)) return "";
        const match = /^(?:\+63|0)(9\d{2})(\d{3})(\d{4})$/.exec(String(value).replace(/[\s-]/g, ""));
        return match ? `0${match[1]} ${match[2]} ${match[3]}` : String(value);
    }

    // A Freshness object from the API (capstone tickets 01, 23) in one line,
    // named by its last good day: "Fresh · good until Mon, Dec 21", "Past ·
    // was good until Yesterday"; "" when there is none. Show FRESHNESS_NOTE
    // with it wherever it appears: it is an estimate.
    const FRESHNESS_LEVELS = {fresh: "Fresh", use_soon: "Use soon"};
    const FRESHNESS_NOTE = "An estimate from the harvest date and the crop's shelf life, not proof of quality.";
    // The last good day; from best_before (the day after) on an answer
    // from a server before ticket 23.
    function goodUntil(value) {
        if (value.good_until) return value.good_until;
        if (!value.best_before) return "";
        return new Date((dayNumber(value.best_before) - 1) * DAY).toISOString().slice(0, 10);
    }
    function freshness(value, now = Date.now()) {
        const last = value ? goodUntil(value) : "";
        if (!last) return "";
        const day = date(last, now);
        if (value.level === "past") return `Past · was good until ${day}`;
        return `${FRESHNESS_LEVELS[value.level] || "Fresh"} · good until ${day}`;
    }

    window.fthFormat = {date, time, dateTime, money, weight, number: plain, distance, duration, today, longDate, place, phone, freshness, FRESHNESS_NOTE};
})();

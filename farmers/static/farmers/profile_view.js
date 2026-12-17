(() => {
    "use strict";
    // What the Farmer's Profile shows (UI refresh ticket 09), from
    // GET /api/farmers/me/. Tested in farmers/test_profile_view.js.
    const UNITS = {hectare: "Hectares (ha)", square_meter: "Square meters (m²)", square_yard: "Square yards (sq yd)"};
    const phone = (profile) => (profile.phone_number ? window.fthFormat.phone(profile.phone_number) : "Not on file");

    function rows(profile) {
        const name = [profile.first_name, profile.middle_name, profile.last_name].filter(Boolean).join(" ");
        return [
            ["Name", name || "Not on file"],
            ["Username", profile.username || "Not on file"],
            ["Phone", phone(profile)],
            ["Account", profile.is_verified === 1 ? "Verified" : "Not verified yet"],
            ["Area unit", UNITS[profile.preferred_area_unit] || UNITS.hectare],
        ];
    }

    window.farmerProfile = {rows, phone};
})();

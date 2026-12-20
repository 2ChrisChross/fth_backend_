// The shared look's stylesheet keeps its promises (UI refresh ticket 05).
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");

const css = fs.readFileSync(path.join(__dirname, "static", "shared", "look.css"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
// Declarations of every rule whose selector list contains `selector`.
function declarations(selector) {
    const found = [];
    for (const match of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
        const selectors = match[1].split(",").map((s) => s.trim());
        if (selectors.includes(selector)) found.push(...match[2].split(";").map((d) => d.trim()).filter(Boolean));
    }
    return found;
}

test("each portal sets its own accent, and only its accent and page tint", () => {
    const accents = {};
    for (const portal of ["farmer", "buyer", "mover", "staff"]) {
        const set = declarations(`.fth[data-portal="${portal}"]`);
        assert.ok(set.length, `${portal} has an accent block`);
        for (const declaration of set) {
            assert.match(declaration, /^--fth-(accent(-[a-z]+)?|page):/, `${portal} may not set ${declaration}`);
        }
        accents[portal] = set.find((d) => d.startsWith("--fth-accent:"));
    }
    assert.equal(accents.buyer, "--fth-accent: #a84300");
    assert.equal(new Set(Object.values(accents)).size, 4, "every portal has a different accent");
});

test("a portal's accent never colours a destructive action", () => {
    for (const selector of [".fth-btn.is-danger", ".fth-btn.is-danger-solid", ".fth-btn.is-danger:hover", ".fth-btn.is-danger-solid:hover", ".tone-danger"]) {
        const set = declarations(selector);
        assert.ok(set.length, `${selector} is styled`);
        for (const declaration of set) {
            assert.doesNotMatch(declaration, /accent/, `${selector}: ${declaration}`);
            if (/^(color|background|border-color|--fth-tone)/.test(declaration)) assert.match(declaration, /var\(--fth-(red|surface)|: #fff$/, `${selector}: ${declaration}`);
        }
    }
});

test("typed text and buttons meet the quality bar", () => {
    assert.ok(declarations(".fth").includes("--fth-text: 16px"));
    assert.ok(declarations(".fth").includes("--fth-tap: 44px"));
    assert.ok(declarations(".fth-btn").includes("min-height: var(--fth-tap)"));
    assert.ok(declarations(".fth-field input").includes("font-size: var(--fth-text)"));
});

// WCAG 2.2 1.4.11: a field's only edge (inputs, selects, tracker circles) is
// --fth-grey-line, so it needs 3:1 against white and every page tint
// (capstone ticket 47). Card lines (--fth-line) are decorative.
function luminance(hex) {
    const channels = hex.replace("#", "").match(/../g).map((pair) => parseInt(pair, 16) / 255);
    const [r, g, b] = channels.map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(one, two) {
    const [light, dark] = [luminance(one), luminance(two)].sort((a, b) => b - a);
    return (light + 0.05) / (dark + 0.05);
}
const token = (selector, name) => {
    const found = declarations(selector).find((d) => d.startsWith(`${name}:`));
    return found && found.split(":")[1].trim();
};

test("the contrast helper agrees with known WCAG figures", () => {
    assert.equal(contrast("#ffffff", "#000000").toFixed(1), "21.0");
    assert.equal(contrast("#d0d5dd", "#ffffff").toFixed(2), "1.47");
});

test("field borders reach 3:1 against white and every page tint", () => {
    const border = token(".fth", "--fth-grey-line");
    assert.ok(border, "--fth-grey-line is set");
    assert.ok(contrast(border, "#ffffff") >= 3, `${border} on white: ${contrast(border, "#ffffff").toFixed(2)}:1`);
    for (const portal of ["farmer", "buyer", "mover", "staff"]) {
        const page = token(`.fth[data-portal="${portal}"]`, "--fth-page");
        assert.ok(contrast(border, page) >= 3, `${border} on ${portal}'s ${page}: ${contrast(border, page).toFixed(2)}:1`);
    }
    assert.ok(declarations(".fth-field input").includes("border: 1px solid var(--fth-grey-line)"));
});

// The phone's More panel holds every menu item that isn't a tab: 18 on the
// Staff dashboard, taller than any phone. It must stay on the screen and
// scroll by itself, or its first items can't be reached (owner 2026-12-21,
// capstone ticket 49).
test("the phone's More panel fits the screen and scrolls by itself", () => {
    const more = declarations(".fth-more");
    const maxHeights = more.filter((d) => d.startsWith("max-height:"));
    assert.ok(maxHeights.some((d) => /100vh/.test(d)), `a 100vh fallback: ${maxHeights}`);
    assert.ok(maxHeights.some((d) => /100dvh/.test(d)), `the dynamic viewport height, so it fits under a phone's address bar: ${maxHeights}`);
    for (const d of maxHeights) assert.match(d, /var\(--fth-tabbar\)/, `bounded above the tab bar: ${d}`);
    assert.ok(more.includes("overflow-y: auto"), "scrolls when taller than the space");
    assert.ok(more.includes("overscroll-behavior: contain"), "scrolling it never scrolls the page behind");
});

// A dialog taller than the screen scrolls inside, and fits the screen a
// phone shows under its address bar, not the taller screen 100vh means
// there (capstone ticket 49).
test("a dialog is never taller than the phone's visible screen", () => {
    const heights = declarations(".fth-dialog").filter((d) => d.startsWith("max-height:"));
    assert.deepEqual(heights, ["max-height: calc(100vh - 32px)", "max-height: calc(100dvh - 32px)"]);
});

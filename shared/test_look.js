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

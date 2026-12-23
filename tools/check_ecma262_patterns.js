#!/usr/bin/env node
/**
 * Verify all regex patterns in schema/template.schema.json compile as
 * ECMA-262 (JavaScript) regular expressions.
 *
 * JSON Schema specifies ECMA-262 regex syntax. Python's re module accepts
 * constructs that JavaScript's RegExp rejects (e.g. \A, \Z, (?P<name>...)).
 * This script extracts every "pattern" value from the schema and compiles
 * each with Node's RegExp in Unicode mode — the strictest ECMA-262 parsing.
 *
 * Usage: node tools/check_ecma262_patterns.js
 * Exit code 0 = all patterns compile; 1 = at least one failure.
 */
"use strict";

const fs = require("fs");
const path = require("path");

const schemaPath = path.join(__dirname, "..", "schema", "template.schema.json");
const schema = JSON.parse(fs.readFileSync(schemaPath, "utf8"));

function findPatterns(obj, loc = "") {
    const results = [];
    if (Array.isArray(obj)) {
        obj.forEach((item, i) => results.push(...findPatterns(item, `${loc}[${i}]`)));
    } else if (typeof obj === "object" && obj !== null) {
        for (const [key, value] of Object.entries(obj)) {
            if (key === "pattern" && typeof value === "string") {
                results.push({ loc, pattern: value });
            } else {
                results.push(...findPatterns(value, loc ? `${loc}.${key}` : key));
            }
        }
    }
    return results;
}

const patterns = findPatterns(schema);
console.log(`Found ${patterns.length} pattern(s) in ${schemaPath}`);

let failures = 0;
for (const { loc, pattern } of patterns) {
    try {
        // Unicode mode enables the strictest ECMA-262 parsing.
        new RegExp(pattern, "u");
        console.log(`  OK   ${loc}`);
    } catch (err) {
        failures++;
        console.error(`  FAIL ${loc}: ${err.message}`);
        console.error(`       pattern: ${pattern}`);
    }
}

if (patterns.length === 0) {
    console.error("No patterns found — schema may be malformed.");
    process.exit(1);
}

if (failures > 0) {
    console.error(`\n${failures} pattern(s) failed ECMA-262 compilation.`);
    process.exit(1);
}

console.log(`\nAll ${patterns.length} pattern(s) compile as ECMA-262 regex.`);

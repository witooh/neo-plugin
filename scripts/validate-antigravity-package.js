#!/usr/bin/env node
/** Validate the Antigravity plugin manifest and, when agy is on PATH, what its loader reads. */

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const root = path.resolve(__dirname, "..");
const MANIFEST = ".antigravity-plugin/plugin.json";

function readJson(rel) {
	const full = path.join(root, rel);
	assert.equal(fs.existsSync(full), true, `${rel} must exist`);
	try {
		return JSON.parse(fs.readFileSync(full, "utf8"));
	} catch (error) {
		const reason = error instanceof Error ? error.message : String(error);
		assert.fail(`${rel} must be valid JSON: ${reason}`);
	}
}

const claudePlugin = readJson(".claude-plugin/plugin.json");
const agyPlugin = readJson(MANIFEST);

assert.equal(
	agyPlugin.$schema,
	"https://antigravity.google/schemas/v1/plugin.json",
	`${MANIFEST} must target the Antigravity v1 schema`,
);
for (const field of ["name", "version", "description", "author", "homepage", "repository", "license"]) {
	assert.deepEqual(agyPlugin[field], claudePlugin[field], `${MANIFEST} ${field} must match .claude-plugin/plugin.json`);
}
assert.equal(agyPlugin.skills, undefined, `${MANIFEST} must not override skills/ — agy loads ./skills by default`);
assert.notEqual(agyPlugin.disabled, true, `${MANIFEST} must not install disabled`);

const setupDoc = path.join(root, "docs", "antigravity-setup.md");
assert.equal(fs.existsSync(setupDoc), true, "docs/antigravity-setup.md must exist");
assert.ok(
	fs.readFileSync(setupDoc, "utf8").includes("agy plugin install"),
	"docs/antigravity-setup.md must document agy plugin install",
);

const skillsDir = path.join(root, "skills");
const skillCount = fs.readdirSync(skillsDir, { withFileTypes: true })
	.filter((entry) => entry.isDirectory() && fs.existsSync(path.join(skillsDir, entry.name, "SKILL.md")))
	.length;

const agy = spawnSync("agy", ["plugin", "validate", "--json", root], { encoding: "utf8" });
if (agy.error && agy.error.code === "ENOENT") {
	process.stdout.write("Antigravity plugin manifest OK (agy CLI not on PATH; skipped agy plugin validate)\n");
	process.exit(0);
}
assert.equal(agy.status, 0, `agy plugin validate failed:\n${agy.stdout || ""}${agy.stderr || ""}`);

const report = JSON.parse(agy.stdout);
assert.equal(report.manifest, MANIFEST, `agy must load ${MANIFEST}, not ${report.manifest}`);
assert.equal(report.components.skills, skillCount, `agy must load all ${skillCount} skills from skills/`);
// Root AGENTS.md (contributor guidance) and the shadowed root plugin.json (omp / Codex manifest)
// are expected in a multi-tool repo:
// https://antigravity.google/docs/build-plugins#warnings-in-multi-tool-repositories
const EXPECTED_WARNING_FILES = new Set(["AGENTS.md", "plugin.json"]);
const unexpected = report.findings.filter(
	(finding) =>
		finding.severity === "error" ||
		(finding.severity === "warning" && !EXPECTED_WARNING_FILES.has(finding.file)),
);
assert.deepEqual(unexpected, [], "agy plugin validate reported unexpected errors or warnings");

process.stdout.write(`Antigravity plugin neo@${agyPlugin.version} OK — agy loads ${report.components.skills} skills\n`);

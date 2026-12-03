#!/usr/bin/env node
// Copies package.json's version into .claude-plugin/plugin.json.
// Runs as part of `npm run version`, immediately after `changeset version`.
// With --check it changes nothing and exits 1 if the two versions differ.

import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const args = process.argv.slice(2);
let checkOnly = false;
let repo = join(dirname(fileURLToPath(import.meta.url)), "..");

for (let i = 0; i < args.length; i += 1) {
  const arg = args[i];
  if (arg === "-h" || arg === "--help") {
    console.log(
      "Usage: node scripts/sync-plugin-version.mjs [--check] [--root <dir>]\n\n" +
        "Copies package.json version into .claude-plugin/plugin.json.\n" +
        "  --check       Exit 1 if versions differ without modifying files.\n" +
        "  --root <dir>  Repository root (default: parent of scripts/).\n" +
        "  -h, --help    Show this help message.",
    );
    process.exit(0);
  } else if (arg === "--check") {
    checkOnly = true;
  } else if (arg === "--root") {
    if (i + 1 >= args.length) {
      console.error("error: --root requires a directory argument");
      process.exit(1);
    }
    repo = resolve(args[i + 1]);
    i += 1;
  } else {
    console.error(`error: unknown option '${arg}' (try --help)`);
    process.exit(1);
  }
}

const pluginPath = join(repo, ".claude-plugin", "plugin.json");

const { version } = JSON.parse(readFileSync(join(repo, "package.json"), "utf8"));
const source = readFileSync(pluginPath, "utf8");
const plugin = JSON.parse(source);

if (plugin.version === version) {
  console.log(`plugin.json version is ${version} (already in sync)`);
  process.exit(0);
}

if (checkOnly) {
  console.error(
    `plugin.json version is ${plugin.version}, package.json is ${version}. Run \`node scripts/sync-plugin-version.mjs\`.`,
  );
  process.exit(1);
}

// Rewrite only the version line, to keep the key order and the formatting.
const updated = source.replace(
  /("version"\s*:\s*")[^"]*(")/,
  `$1${version}$2`,
);

if (JSON.parse(updated).version !== version) {
  console.error(`Could not find a version field to replace in ${pluginPath}.`);
  process.exit(1);
}

writeFileSync(pluginPath, updated);
console.log(`plugin.json version ${plugin.version} -> ${version}`);

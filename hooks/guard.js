#!/usr/bin/env node
/**
 * PreToolUse guard for shell commands. It reads the command text and runs nothing from it.
 *
 *   deny  push to develop/main or the uat/prd tag of a Neo repo, any UAT or Production write,
 *         migration-down against a database that is not on localhost
 *   ask   any SIT write, and a write whose environment cannot be read from the command
 *
 * It is a safety net, not a security boundary: a script file, an alias, or a browser call is not seen.
 */

const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const PROTECTED = new Set(["develop", "main", "master", "uat", "prd"]);
const NEO_REMOTE = /awesome-poc-th\.com(?::|\/)(?:\d+\/)?(?:libero-engineering|auxiliary-systems)\//;
const KEYWORDS = new Set(["if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time"]);
const SHELLS = new Set(["bash", "sh", "zsh", "dash"]);
const CURRENT_BRANCH = /^\s*git\s+(?:branch\s+--show-current|rev-parse\s+--abbrev-ref\s+HEAD|symbolic-ref\s+--short\s+HEAD)\s*$/;

const verdicts = [];
const deny = (reason) => verdicts.push(["deny", reason]);
const ask = (reason) => verdicts.push(["ask", reason]);
const unresolved = (text) => /[$`{}]/.test(text);

// ---------------------------------------------------------------- shell text → simple commands

/** Index of the `"` that closes the one at `start`. */
function closeQuote(src, start) {
	let i = start + 1;
	while (i < src.length && src[i] !== '"') {
		if (src[i] === "$" && src[i + 1] === "(") i = closeParen(src, i + 1);
		else i += src[i] === "\\" ? 2 : 1;
	}
	return i;
}

/** Index just past the `)` that closes the `(` at `start`. */
function closeParen(src, start) {
	let depth = 0;
	for (let i = start; i < src.length; i++) {
		const c = src[i];
		if (c === "\\") i++;
		else if (c === "'") i = src.indexOf("'", i + 1) < 0 ? src.length : src.indexOf("'", i + 1);
		else if (c === '"') i = closeQuote(src, i);
		else if (c === "(") depth++;
		else if (c === ")" && --depth === 0) return i + 1;
	}
	return src.length;
}

/** The expansion at `src[i]` (`$x`, `${x}`, `$(...)`, or backticks) and the index after it. */
function readExpansion(src, i) {
	if (src[i] === "`") {
		const end = src.indexOf("`", i + 1);
		const stop = end < 0 ? src.length : end;
		return [{ sub: src.slice(i + 1, stop), raw: src.slice(i, stop + 1) }, stop + 1];
	}
	if (src[i + 1] === "(") {
		const end = closeParen(src, i + 1);
		return [{ sub: src.slice(i + 2, end - 1), raw: src.slice(i, end) }, end];
	}
	const match = /^\$(?:(\w+)|\{(\w+)(?::?-([^${}]*))?\}|\{[^}]*\}|[@*#?$!-])/.exec(src.slice(i));
	if (!match) return ["$", i + 1];
	return [{ name: match[1] ?? match[2], fallback: match[3], raw: match[0] }, i + match[0].length];
}

/** Simple commands in order: `words` are lists of text and expansion pieces. */
function parse(src) {
	const commands = [];
	let command = { words: [], stdin: null, piped: false };
	let word = null;
	let redirect = null;
	let heredocs = [];

	const add = (piece) => {
		word ??= [];
		word.push(piece);
	};
	const endWord = () => {
		if (word === null) return;
		if (redirect === "<<<") command.stdin = word;
		else if (redirect?.heredoc) heredocs.push({ command, tabs: redirect.tabs, end: word.join("") });
		else if (redirect === "<") command.stdinFile = word;
		else if (redirect === null) command.words.push(word);
		redirect = null;
		word = null;
	};
	const endCommand = (piped = false) => {
		endWord();
		if (command.words.length > 0) commands.push(command);
		command = { words: [], stdin: null, piped };
	};

	for (let i = 0; i < src.length; ) {
		const c = src[i];
		if (c === "\\") {
			if (src[i + 1] !== "\n") add(src[i + 1] ?? "");
			i += 2;
		} else if (c === "'") {
			const end = src.indexOf("'", i + 1);
			add(src.slice(i + 1, end < 0 ? src.length : end));
			i = end < 0 ? src.length : end + 1;
		} else if (c === '"') {
			add("");
			for (i++; i < src.length && src[i] !== '"'; ) {
				if (src[i] === "\\" && /["\\$`\n]/.test(src[i + 1] ?? "")) {
					if (src[i + 1] !== "\n") add(src[i + 1]);
					i += 2;
				} else if (src[i] === "$" || src[i] === "`") {
					const [piece, next] = readExpansion(src, i);
					add(piece);
					i = next;
				} else add(src[i++]);
			}
			i++;
		} else if (c === "$" || c === "`") {
			const [piece, next] = readExpansion(src, i);
			add(typeof piece === "string" ? piece : { ...piece, split: true });
			i = next;
		} else if (c === "#" && word === null) {
			while (i < src.length && src[i] !== "\n") i++;
		} else if (c === "<" && src[i + 1] === "(") {
			const end = closeParen(src, i + 1);
			add({ sub: src.slice(i + 2, end - 1), raw: src.slice(i, end) });
			i = end;
		} else if (c === "<" || c === ">" || (c === "&" && src[i + 1] === ">")) {
			if (word?.length === 1 && /^\d$/.test(word[0])) word = null;
			endWord();
			const operator = /^(?:<<<|<<-?|<[&>]?|&?>>?[&|]?)/.exec(src.slice(i))[0];
			redirect = operator.startsWith("<<") && operator !== "<<<" ? { heredoc: true, tabs: operator === "<<-" } : operator;
			i += operator.length;
		} else if (c === "\n") {
			endCommand();
			i++;
			for (const { command: owner, tabs, end } of heredocs) {
				const lines = [];
				while (i < src.length) {
					const stop = src.indexOf("\n", i) < 0 ? src.length : src.indexOf("\n", i);
					const line = tabs ? src.slice(i, stop).replace(/^\t+/, "") : src.slice(i, stop);
					i = stop + 1;
					if (line === end) break;
					lines.push(line);
				}
				owner.stdin = [lines.join("\n")];
			}
			heredocs = [];
		} else if (/\s/.test(c)) {
			endWord();
			i++;
		} else if (c === "|" && src[i + 1] !== "|") {
			endCommand(true);
			i += src[i + 1] === "&" ? 2 : 1;
		} else if (/[;&|()]/.test(c)) {
			endCommand();
			i++;
		} else {
			add(c);
			i++;
		}
	}
	endCommand();
	return commands;
}

// ---------------------------------------------------------------- environment and git lookups

function variable(name, ctx) {
	return ctx.vars[name] ?? process.env[name];
}

function expand(word, ctx) {
	let text = "";
	for (const piece of word) {
		if (typeof piece === "string") text += piece;
		else if (piece.sub !== undefined) {
			text += CURRENT_BRANCH.test(piece.sub) ? (currentBranch(ctx.dir, ctx) ?? piece.raw) : piece.raw;
		} else text += (piece.name && variable(piece.name, ctx)) ?? piece.fallback ?? piece.raw;
	}
	return text;
}

function git(dir, ...args) {
	try {
		return execFileSync("git", ["-C", dir, ...args], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
	} catch {
		return null;
	}
}

function currentBranch(dir, ctx) {
	if (dir === null) return null;
	return ctx.branches[dir] ?? git(dir, "symbolic-ref", "--short", "HEAD");
}

function pushDestination(dir, ctx) {
	if (dir === null) return "$dir";
	if (ctx.branches[dir]) return ctx.branches[dir];
	return git(dir, "rev-parse", "--abbrev-ref", "@{push}")?.replace(/^[^/]+\//, "") ?? currentBranch(dir, ctx) ?? "";
}

/** A repo that cannot be identified counts as Neo; one without that remote does not. */
function isNeo(dir, remote) {
	if (remote && /[:/]/.test(remote) && !unresolved(remote)) return NEO_REMOTE.test(remote);
	if (dir === null) return true;
	return NEO_REMOTE.test(git(dir, "remote", "get-url", "--push", remote && !unresolved(remote) ? remote : "origin") ?? "");
}

function resolveDir(dir, target) {
	if (unresolved(target)) return null;
	const home = target.replace(/^~(?=\/|$)/, process.env.HOME ?? "~");
	if (path.isAbsolute(home)) return home;
	return dir === null ? null : path.resolve(dir, home);
}

/** Contexts, account ids, Kafka brokers, and cluster ids that the neo-*-<stage> skills bind. */
function bindings(stage) {
	return ["core", "aux"].flatMap((domain) => {
		const skill = fs.readFileSync(path.join(__dirname, "..", "skills", `neo-${domain}-${stage}`, "SKILL.md"), "utf8");
		return [...skill.matchAll(/^(?:(?:CTX|EXPECTED_ACCOUNT|KAFKA_BROKER)=|CLUSTER=\w+-\w+-)(\w+(?:-neo\S*)?)/gm)].map((match) => match[1]);
	});
}

/** UAT, Production, SIT, or null, from names, the skill bindings, and the profile env variables. */
function environmentOf(text) {
	const names = (stage) => bindings(stage).some((name) => text.toLowerCase().includes(name));
	const profiles = (stage) =>
		Object.entries(process.env).some(
			([key, value]) => value && key.startsWith(`NEO_${stage}_`) && key.endsWith("_AWS_PROFILE") && text.split(/[\s=]+/).includes(value),
		);
	if (/(?<![a-z])uat(?![a-z])/i.test(text) || names("uat") || profiles("UAT")) return "UAT";
	if (/(?<![a-z])(?:prd|prod|production)(?![a-z])/i.test(text)) return "Production";
	if (/(?<![a-z])sit(?![a-z])/i.test(text) || names("sit") || profiles("SIT")) return "SIT";
	return null;
}

/** `target` names where the write goes; null or an unresolved name falls back to the whole command. */
function write(target, what, ctx, askWhenUnknown = true) {
	const unknown = target === null || unresolved(target);
	const environment = environmentOf(target ?? "") ?? (unknown ? environmentOf(ctx.source) : null);
	if (environment === "SIT") ask(`คำสั่งนี้เขียน SIT (${what})`);
	else if (environment) deny(`${environment} อ่านได้อย่างเดียว แต่คำสั่งนี้เขียน (${what}) ให้ส่งคำสั่งนี้ให้ผู้ใช้รันเอง`);
	else if (unknown && askWhenUnknown) ask(`คำสั่งนี้เขียนข้อมูล (${what}) แต่ดูไม่ออกว่าเป็น SIT หรือ UAT ให้เขียนชื่อปลายทางตรงๆ ในคำสั่ง`);
}

// ---------------------------------------------------------------- arguments

/**
 * Splits arguments into options and positionals. `short` lists the letters that take a value;
 * `long` says whether a `--name` takes one.
 */
function options(args, short, long) {
	const found = {};
	const rest = [];
	const set = (name, value) => {
		found[name] ??= [];
		found[name].push(value);
	};
	for (let i = 0; i < args.length; i++) {
		const arg = args[i];
		if (arg === "--") break;
		if (arg.startsWith("--")) {
			const equals = arg.indexOf("=");
			if (equals > 0) set(arg.slice(0, equals), arg.slice(equals + 1));
			else set(arg, long(arg) ? args[++i] : "");
		} else if (/^-./.test(arg)) {
			for (let j = 1; j < arg.length; j++) {
				if (!short.includes(arg[j])) set(`-${arg[j]}`, "");
				else {
					set(`-${arg[j]}`, arg.slice(j + 1) || args[++i]);
					break;
				}
			}
		} else rest.push(arg);
	}
	const get = (...names) => names.flatMap((name) => found[name] ?? []).filter((value) => value !== undefined);
	return { get, has: (...names) => names.some((name) => name in found), rest };
}

const oneOf = (...names) => (name) => names.includes(name);

// ---------------------------------------------------------------- git and GitLab

function checkGit(args, ctx) {
	let { dir } = ctx;
	let i = 0;
	for (; i < args.length && args[i].startsWith("-"); i++) {
		if (args[i] === "-C") dir = resolveDir(dir, args[++i] ?? "");
		else if (["-c", "--git-dir", "--work-tree", "--namespace"].includes(args[i])) i++;
	}
	const [subcommand, ...rest] = args.slice(i);
	if (subcommand === "checkout" || subcommand === "switch") {
		const created = rest.findIndex((arg) => /^(?:-[bBcC]|--create|--force-create|--orphan)$/.test(arg));
		const names = rest.filter((arg) => !arg.startsWith("-"));
		const branch = created >= 0 ? rest[created + 1] : names.length === 1 && !rest.includes("--") ? names[0] : null;
		if (branch && dir !== null) ctx.branches[dir] = branch;
	}
	if (subcommand !== "push") return;

	const push = options(rest, "o", oneOf("--push-option", "--receive-pack", "--exec", "--repo"));
	if (push.has("-n", "--dry-run")) return;
	const [remote = push.get("--repo")[0], ...refs] = push.rest;
	const targets = refs.map((ref) => {
		const name = ref.replace(/^\+/, "").replace(/^.*:/, "").replace(/^refs\/(?:heads|tags)\//, "");
		return name === "HEAD" || name === "@" ? (currentBranch(dir, ctx) ?? "$HEAD") : name;
	});
	if (push.has("--all", "--branches", "--mirror")) targets.push("*");
	else if (push.has("--tags") && push.has("-f", "--force")) targets.push("uat");
	else if (refs.length === 0 && !push.has("--tags")) targets.push(pushDestination(dir, ctx));

	const blocked = targets.find((name) => PROTECTED.has(name) || name === "" || name.includes("*") || unresolved(name));
	if (blocked === undefined || !isNeo(dir, remote)) return;
	if (blocked === "uat" || blocked === "prd") deny(`ห้ามย้าย tag \`${blocked}\` เพราะ ArgoCD จะ deploy ขึ้น ${blocked === "uat" ? "UAT" : "Production"} ทันที ให้ผู้ใช้ทำเอง`);
	else if (PROTECTED.has(blocked)) deny(`ห้าม push เข้า \`${blocked}\` ของ repo Neo ให้ push branch ของงานแล้วเปิด MR`);
	else if (blocked.includes("*")) deny("ห้าม push ทุก branch พร้อมกันใน repo Neo เพราะรวม develop/main ให้ระบุ branch ของงาน");
	else deny("อ่านปลายทางของ git push ไม่ออก ให้เขียน path ของ repo และชื่อ branch ตรงๆ ในคำสั่ง ไม่ใช้ตัวแปร");
}

function checkGlab(args) {
	if (args[0] !== "api") return;
	const api = options(args.slice(1), "XfFH", oneOf("--method", "--field", "--raw-field", "--header", "--input", "--hostname"));
	const method = api.get("-X", "--method")[0] ?? (api.has("-f", "-F", "--field", "--raw-field", "--input") ? "POST" : "GET");
	const text = args.join(" ");
	const tag = /repository\/tags/.test(text) && /\b(uat|prd)\b/.exec(text)?.[1];
	if (tag && method.toUpperCase() !== "GET") deny(`ห้ามย้าย tag \`${tag}\` ผ่าน GitLab API ให้ผู้ใช้ทำเอง`);
}

// ---------------------------------------------------------------- clusters and cloud

const KUBECTL_WRITES = new Set(
	"apply create delete patch replace scale autoscale exec edit set annotate label rollout expose run cordon uncordon drain taint cp attach debug".split(" "),
);
const ARGOCD_WRITES = new Set(
	"sync rollback delete set unset patch patch-resource delete-resource create edit terminate-op add rm add-source remove-source run".split(" "),
);
const AWS_READS =
	/^(?:describe|list|get|batch-get|head|lookup|search|filter|select|scan|query|tail|wait|simulate|validate|check|estimate|help|ls|presign|decrypt|start-query|stop-query|start-live-tail|update-kubeconfig|generate-db-auth-token)/;

function currentContext(ctx) {
	if (ctx.kubeContext) return ctx.kubeContext;
	const file = (variable("KUBECONFIG", ctx) ?? "").split(":")[0] || path.join(process.env.HOME ?? "", ".kube", "config");
	try {
		return /^current-context:\s*"?([^"\s]+)/m.exec(fs.readFileSync(file, "utf8"))?.[1] ?? "";
	} catch {
		return "";
	}
}

function checkKubectl(args, ctx) {
	const long = oneOf("--context", "--namespace", "--kubeconfig", "--cluster", "--user", "--server");
	const kubectl = options(args, "nsfloc", long);
	const [verb, action, name] = kubectl.rest;
	if (verb === "config" && action === "use-context") ctx.kubeContext = name;
	if (!KUBECTL_WRITES.has(verb) || (verb === "rollout" && /^(?:status|history)$/.test(action))) return;
	if (kubectl.has("--dry-run") && kubectl.get("--dry-run")[0] !== "none") return;
	write(kubectl.get("--context")[0] ?? currentContext(ctx), `kubectl ${verb}`, ctx);
}

function checkArgocd(args, ctx) {
	const argocd = options(args, "", oneOf("--server", "--auth-token", "--config", "--grpc-web-root-path"));
	const [group, action, subaction] = argocd.rest;
	const verb = action === "actions" ? subaction : action;
	if (ARGOCD_WRITES.has(verb)) write(argocd.get("--server")[0] ?? variable("ARGOCD_SERVER", ctx) ?? null, `argocd ${group} ${verb}`, ctx);
}

function checkAws(args, ctx) {
	const aws = options(args, "", (name) => !name.startsWith("--no-") && !["--debug", "--recursive", "--delete", "--dryrun", "--quiet"].includes(name));
	const [service, action = "help", ...paths] = aws.rest;
	if (["sts", "sso", "configure", "help", undefined].includes(service) || AWS_READS.test(action)) return;
	if (service === "s3" && /^(?:cp|sync)$/.test(action) && !paths.at(-1)?.startsWith("s3://")) return;
	const profile = aws.get("--profile")[0] ?? variable("AWS_PROFILE", ctx) ?? "";
	write(`${args.join(" ")} ${profile}`, `aws ${service} ${action}`, ctx);
}

function checkCurl(args, ctx) {
	const long = (name) => /^--(?:request|data.*|json|form.*|upload-file|url|header|user|output|cookie.*|max-time|connect-timeout|write-out|resolve|cacert|cert|key|retry)$/.test(name);
	const curl = options(args, "XdFTHouAbcemwxrCEKtUyYzQP", long);
	const sends = curl.has("-d", "-F", "-T", "--json", "--upload-file") || args.some((arg) => /^--(?:data|form)/.test(arg));
	const method = curl.get("-X", "--request")[0] ?? (sends && !curl.has("-G", "--get") ? "POST" : "GET");
	if (/^(?:GET|HEAD|OPTIONS)$/i.test(method)) return;
	for (const url of [...curl.rest, ...curl.get("--url")]) {
		if (!/\/_(?:search|msearch|count)(?:\?|$)/.test(url)) write(url, `HTTP ${method.toUpperCase()}`, ctx, false);
	}
}

function checkKafka(name, args, ctx) {
	const writes =
		/^(?:kcat|kafkacat)$/.test(name) ? args.some((arg) => /^-[A-Za-z]*P$/.test(arg))
		: /producer|delete-records/.test(name) || args.some((arg) => /^--(?:create|delete|alter|reset-offsets|add|remove)$/.test(arg));
	if (writes) write(args.join(" "), name, ctx);
}

// ---------------------------------------------------------------- databases

const isLocal = (host) => /^(?:|localhost|127\..*|::1|\[::1\]|0\.0\.0\.0|host\.docker\.internal|\/.*)$/.test(host);

function hostOf(value) {
	const url = /^\w+:\/\/(?:[^@/]*@)?(\[[^\]]+\]|[^:/?]*)/.exec(value);
	return url ? url[1] : (/\bhost=(\S+)/.exec(value)?.[1] ?? value);
}

function writesSql(sql) {
	if (/read_only\s*(?:=|to)\s*'?(?:off|false|0)/i.test(sql)) return true;
	const code = sql.replace(/--.*$|\/\*[\s\S]*?\*\//gm, " ").replace(/'(?:[^']|'')*'|"[^"]*"/g, "x");
	if (/\binto\s+\w|\bdelete\s+from\b|\bupdate\b[^;]+\bset\b/i.test(code)) return true;
	return code
		.split(";")
		.some((statement) =>
			/^\s*(?:(?:insert|update|delete|merge|truncate|drop|alter|create|grant|revoke|reindex|vacuum|cluster|refresh|call|do|comment|reassign|import|lock)\b|\\?copy\s+[^()]*?\bfrom\b)/i.test(statement),
		);
}

function checkPsql(args, stdin, ctx, cluster) {
	const long = oneOf("--host", "--port", "--username", "--dbname", "--command", "--file", "--variable", "--set", "--output");
	const psql = options(args, "hpUdcfvPFRTLo", long);
	const connection = [...psql.get("-d", "--dbname"), ...psql.rest].find((value) => /:\/\/|\bhost=/.test(value));
	const host = cluster ?? psql.get("-h", "--host")[0] ?? (connection ? hostOf(connection) : (variable("PGHOST", ctx) ?? ""));

	const statements = [...psql.get("-c", "--command")];
	let unread = false;
	for (const name of psql.get("-f", "--file")) {
		if (name === "-") continue;
		const file = resolveDir(ctx.dir, name);
		if (file !== null && fs.existsSync(file)) statements.push(fs.readFileSync(file, "utf8"));
		else unread = true;
	}
	if (stdin !== null) statements.push(stdin);
	unread ||= statements.some((sql) => /^\s*(?:\$\w+|\$\{[^}]*\}|\$\([\s\S]*\)|`[^`]*`)\s*;?\s*$/.test(sql));
	if (unread || statements.some(writesSql)) write(host, unread ? "psql ที่อ่าน SQL ไม่ได้" : "SQL write", ctx);
}

/** `down` must stay on localhost; other migrations follow the write rule of their environment. */
function checkMigration(hosts, down, ctx) {
	const host = hosts.find((value) => !isLocal(value));
	if (host === undefined) return;
	if (down) deny("migration-down ลบ schema และข้อมูล ใช้ได้กับ localhost เท่านั้น ถ้าเป็น localhost ให้เขียน host ตรงๆ ในคำสั่ง");
	else write(host, "database migration", ctx);
}

function checkMigrate(args, ctx) {
	const databases = [];
	const rest = [];
	for (let i = 0; i < args.length; i++) {
		const flag = /^--?(database|path|source|lock-timeout|prefetch)(?:=(.*))?$/.exec(args[i]);
		if (flag) {
			const value = flag[2] ?? args[++i] ?? "";
			if (flag[1] === "database") databases.push(hostOf(value));
		} else if (!args[i].startsWith("-")) rest.push(args[i]);
	}
	if (/^(?:down|drop|up|goto|force)$/.test(rest[0])) checkMigration(databases, /^(?:down|drop)$/.test(rest[0]), ctx);
}

const DATABASE_KEYS = ["DATABASE_URL", "PG_CONNECTION_URL", "PG_URL", "PG_HOST", "DB_HOST", "POSTGRES_HOST"];

/** Variables from the env file a Makefile includes, e.g. `include $(ENV_FILE)`. */
function makeEnvFile(dir, assigned) {
	const values = {};
	if (dir === null) return values;
	const read = (name) => {
		try {
			return fs.readFileSync(path.resolve(dir, name), "utf8");
		} catch {
			return "";
		}
	};
	const makefile = read("Makefile");
	for (const [, name] of makefile.matchAll(/^-?include\s+(\S+)/gm)) {
		const envFile = assigned.ENV_FILE ?? /^ENV_FILE\s*[?:]?=\s*(\S+)/m.exec(makefile)?.[1] ?? "";
		for (const [, key, value] of read(name.replace("$(ENV_FILE)", envFile)).matchAll(/^(?:export\s+)?(\w+)\s*[?:]?=\s*["']?([^"'\s]*)/gm)) {
			values[key] = value;
		}
	}
	return values;
}

function checkMake(args, ctx) {
	const make = options(args, "Cfjo", oneOf("--directory", "--file"));
	const target = make.rest.find((name) => /migrat\w*-(?:down|up|force)/.test(name));
	if (!target || make.has("-n", "--dry-run", "--just-print")) return;
	const assigned = Object.fromEntries(make.rest.filter((arg) => /^\w+=/.test(arg)).map((arg) => arg.split(/=(.*)/s, 2)));
	const dir = make.get("-C", "--directory").reduce(resolveDir, ctx.dir);
	const fromFile = makeEnvFile(dir, assigned);
	const hosts = DATABASE_KEYS.map((key) => assigned[key] ?? fromFile[key] ?? variable(key, ctx)).filter((value) => value !== undefined);
	checkMigration(hosts.map(hostOf), /-down/.test(target), ctx);
}

// ---------------------------------------------------------------- walk

const WRAPPER_VALUES = { sudo: "ugpC", env: "uSC", xargs: "InPLsdE", timeout: "sk", nohup: "", command: "", exec: "a", nice: "n" };

/** Drops keywords, assignments, and wrappers such as `env` or `xargs` in front of the real command. */
function unwrap(words, vars) {
	const args = [...words];
	while (args.length > 0) {
		const assignment = /^(\w+)=([\s\S]*)$/.exec(args[0]);
		const wrapper = path.basename(args[0]);
		if (KEYWORDS.has(args[0])) args.shift();
		else if (assignment) {
			vars[assignment[1]] = assignment[2];
			args.shift();
		} else if (wrapper in WRAPPER_VALUES) {
			args.shift();
			while (args[0]?.startsWith("-")) {
				const flag = args.shift();
				if (flag.length === 2 && WRAPPER_VALUES[wrapper].includes(flag[1])) args.shift();
			}
			if (wrapper === "timeout") args.shift();
			if (wrapper === "xargs") args.push("$xargs");
		} else break;
	}
	return args;
}

function inspect(command, previous, ctx) {
	for (const piece of [...command.words, command.stdin ?? []].flat()) {
		if (piece.sub !== undefined) walk(piece.sub, { ...ctx, vars: { ...ctx.vars }, branches: { ...ctx.branches } });
	}
	const words = command.words.flatMap((word) => {
		const text = expand(word, ctx);
		return word.length === 1 && word[0].split && word[0].sub === undefined ? text.split(/\s+/).filter(Boolean) : [text];
	});
	const local = {};
	const args = unwrap(words, local);
	command.args = args;
	if (args.length === 0) {
		Object.assign(ctx.vars, local);
		return;
	}
	const name = path.basename(args.shift());
	const scope = Object.keys(local).length === 0 ? ctx : { ...ctx, vars: { ...ctx.vars, ...local } };

	let stdin = command.stdin === null ? null : expand(command.stdin, ctx);
	if (command.stdinFile) stdin = `$(${expand(command.stdinFile, ctx)})`;
	else if (stdin === null && command.piped && previous) {
		stdin = /^(?:echo|printf)$/.test(previous.name) ? previous.args.join(" ") : (previous.stdin ?? "$(pipe)");
	}
	Object.assign(command, { name, stdin });

	if (name === "export" || name === "declare" || name === "local") unwrap(args.filter((arg) => !arg.startsWith("-")), ctx.vars);
	else if (name === "cd" || name === "pushd") ctx.dir = resolveDir(ctx.dir, args.find((arg) => !/^-./.test(arg)) ?? "~");
	else if (name === "eval") walk(args.join(" "), scope);
	else if (SHELLS.has(name)) {
		const flag = args.findIndex((arg) => /^-\w*c$/.test(arg));
		if (flag >= 0) walk(args[flag + 1] ?? "", { ...scope });
		else if (stdin !== null && args.every((arg) => arg.startsWith("-"))) walk(stdin, { ...scope });
	} else if (name === "git") checkGit(args, scope);
	else if (name === "glab") checkGlab(args);
	else if (name === "kubectl") checkKubectl(args, scope);
	else if (name === "argocd") checkArgocd(args, scope);
	else if (name === "aws") checkAws(args, scope);
	else if (name === "curl") checkCurl(args, scope);
	else if (name === "psql") checkPsql(args, stdin, scope);
	else if (/^(?:kcat|kafkacat|kafka-[\w-]+(?:\.sh)?)$/.test(name)) checkKafka(name, args, scope);
	else if (name === "migrate") checkMigrate(args, scope);
	else if (name === "make" || name === "gmake") checkMake(args, scope);
	else if (name === "go") {
		const tool = args.findIndex((arg) => /(?:^|\/)migrate$/.test(arg));
		if (tool >= 0) checkMigrate(args.slice(tool + 1), scope);
	} else if (args.includes("--psql")) {
		const split = args.indexOf("--psql");
		const context = options(args.slice(0, split), "", () => true).get("--context")[0] ?? currentContext(scope);
		checkPsql(args.slice(split + 1).filter((arg) => arg !== "--"), stdin, scope, context);
	}
}

function walk(src, ctx) {
	let previous = null;
	for (const command of parse(src)) {
		inspect(command, previous, ctx);
		previous = command;
	}
}

const event = JSON.parse(fs.readFileSync(0, "utf8"));
const source = event.tool_input?.command;
if (typeof source === "string") {
	try {
		walk(source, { dir: event.cwd ?? process.cwd(), vars: {}, branches: {}, source });
	} catch (error) {
		ask(`อ่านคำสั่งนี้ไม่สำเร็จ (${error.message}) จึงตรวจไม่ได้`);
	}
	const verdict = verdicts.find(([decision]) => decision === "deny") ?? verdicts[0];
	if (verdict) {
		const [permissionDecision, reason] = verdict;
		const output = { hookEventName: "PreToolUse", permissionDecision, permissionDecisionReason: `neo guard: ${reason}` };
		process.stdout.write(JSON.stringify({ hookSpecificOutput: output }));
	}
}

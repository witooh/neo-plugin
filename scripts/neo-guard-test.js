#!/usr/bin/env node
/** Feeds simulated PreToolUse events to hooks/guard.js. Runs none of the commands it lists. */

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { after, test } = require("node:test");

const guard = path.resolve(__dirname, "..", "hooks", "guard.js");
const work = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "neo-guard-")));
after(() => fs.rmSync(work, { recursive: true }));

const NEO = "git@ssh-gitlab.awesome-poc-th.com:libero-engineering/core/demo-service.git";

function repo(name, remote, branch) {
	const dir = path.join(work, name);
	const git = (...args) => {
		const run = spawnSync("git", ["-C", dir, "-c", "user.name=t", "-c", "user.email=t@t", ...args]);
		assert.equal(run.status, 0, String(run.stderr));
	};
	fs.mkdirSync(dir);
	git("init", "-q", "-b", branch);
	git("commit", "-q", "--allow-empty", "-m", "x");
	git("remote", "add", "origin", remote);
	return { dir, git };
}

const onMain = repo("on-main", NEO, "main").dir;
const onFix = repo("on-fix", NEO, "fix/x").dir;
const auxFix = repo("aux", "https://ssh-gitlab.awesome-poc-th.com/auxiliary-systems/consent/tc-service.git", "fix/x").dir;
const personal = repo("personal", "git@ssh-gitlab.awesome-poc-th.com:someone/functional-spec.git", "main").dir;
const github = repo("github", "git@github.com:someone/tool.git", "main").dir;
const tracking = repo("tracking", NEO, "fix/x");
tracking.git("update-ref", "refs/remotes/origin/develop", "HEAD");
tracking.git("config", "branch.fix/x.remote", "origin");
tracking.git("config", "branch.fix/x.merge", "refs/heads/develop");
tracking.git("config", "push.default", "upstream");

fs.writeFileSync(path.join(work, "write.sql"), "DELETE FROM t;");
fs.writeFileSync(path.join(work, "read.sql"), "SELECT 1;");
const kubeconfig = (context) => {
	const file = path.join(work, `kubeconfig-${context}`);
	fs.writeFileSync(file, `apiVersion: v1\ncurrent-context: ${context}\n`);
	return file;
};
const onProduction = { KUBECONFIG: kubeconfig("core-neo-prd") };
const onUat = { KUBECONFIG: kubeconfig("core-neo-uat") };

function decide(command, cwd, env = {}) {
	const run = spawnSync(process.execPath, [guard], {
		input: JSON.stringify({ hook_event_name: "PreToolUse", tool_name: "Bash", tool_input: { command }, cwd }),
		env: { PATH: process.env.PATH, HOME: work, ...env },
		encoding: "utf8",
	});
	assert.equal(run.status, 0, run.stderr);
	if (run.stdout === "") return "allow";
	const output = JSON.parse(run.stdout).hookSpecificOutput;
	assert.equal(output.hookEventName, "PreToolUse");
	assert.ok(output.permissionDecisionReason.length > 0);
	return output.permissionDecision;
}

function cases(name, expected, cwd, commands, env) {
	for (const command of commands) {
		test(`${name}: ${command.replace(/\n/g, "\\n")}`, () => {
			assert.equal(decide(command, cwd, env), expected);
		});
	}
}

cases("protected ref", "deny", onFix, [
	"git push origin main",
	"git push origin develop",
	"git push -u origin HEAD:develop",
	"git push origin +fix/x:refs/heads/main",
	"git push origin fix/x main",
	"git push origin prd main",
	"git push --tags --force origin develop",
	"git push --all origin",
	"git push --mirror origin",
	"git push -o ci.skip origin main",
	"git push origin 'refs/heads/*'",
	"git push origin main 2>&1 | tail -3",
	"git status && git push origin main",
	"git fetch\ngit push origin main",
	"(git push origin main)",
	"if true; then git push origin main; fi",
	"GIT_SSH_COMMAND=ssh git push origin main",
	"env A=1 git push origin main",
	"git -c push.default=current push origin main",
	"bash -c 'git push origin main'",
	"bash -lc \"git push origin main\"",
	"eval 'git push origin main'",
	"bash <<'E'\ngit push origin main\nE",
	"echo \"$(git push origin main)\"",
	"X=$(echo \"a) b\"); git push origin main",
	"X=\"$(jq -r \"$(cat f)\" x)\"; git push origin main",
	"cat <&3; git push origin main",
	"B=main; git push origin $B",
	"git push origin \"$SOME_UNSET_NAME\"",
	"git checkout main && git push",
]);
cases("protected ref, current branch", "deny", onMain, ["git push", "git push origin", "git push origin HEAD", "git push -f"]);
cases("protected ref, upstream", "deny", tracking.dir, ["git push"]);
cases("protected ref, other directory", "deny", work, [
	`git -C ${onFix} push origin main`,
	`cd ${onFix} && git push origin main`,
	`cd ${work}; cd on-main; git push`,
	`git push ${NEO} HEAD:main`,
	`git -C ${auxFix} push origin develop`,
	`D=${onFix}; git -C "$D" push origin main`,
]);

cases("normal git", "allow", onFix, [
	"git push",
	"git push -u origin fix/x",
	"git push origin HEAD",
	"git push --force-with-lease origin fix/x",
	"git push -u origin fix/x:fix/x",
	"B=fix/x; git push -u origin \"$B\"",
	"git push origin \"$(git branch --show-current)\"",
	"git push origin feature/main-menu",
	"git push origin v6.2.1",
	"git push --dry-run origin main",
	"git checkout -b fix/y && git push -u origin fix/y",
	"git reset --hard origin/main && git clean -fd",
	"git fetch origin main && git log origin/main",
	"git pull --ff-only origin develop",
	"git worktree add --no-track -b fix/z .claude/worktrees/fix+z origin/develop",
	"echo 'git push origin main'",
	"grep -rn \"git push origin main\" docs",
	"git commit -m 'never git push origin main'",
	"cat > note.md <<'E'\ngit push origin main\nkubectl --context core-neo-prd delete pod x\nE",
	"# git push origin main",
	"glab mr create --target-branch develop --source-branch fix/x",
	"glab api projects/1/repository/tags",
	"make test-short",
]);
cases("tag of a Neo repo", "allow", onMain, [
	"git push origin uat",
	"git push -f origin refs/tags/prd",
	"git push origin HEAD:refs/tags/uat",
	"git push origin :refs/tags/uat",
	"git push --delete origin prd",
	"glab api -X POST 'projects/1/repository/tags?tag_name=uat&ref=main'",
	"glab api projects/1/repository/tags -f tag_name=prd -f ref=main",
	"glab api -X DELETE projects/1/repository/tags/uat",
	"git push origin tag uat",
	"git push --tags --force",
	"git push -f origin 'refs/tags/*'",
	"git tag -f uat && git push -f origin uat",
]);
cases("repo outside Neo", "allow", github, ["git push", "git push origin main", "git push origin main --tags"]);
cases("personal repo on the same host", "allow", personal, ["git push origin main"]);

cases("Production write", "deny", work, [
	"kubectl --context core-neo-prd delete pod x -n core-systems",
	"kubectl delete pod x --context=aux-neo-prod",
	"CTX=core-neo-prd; kubectl --context \"$CTX\" rollout restart deploy/x",
	"kubectl --context \"$CTX\" delete pod x # production",
	"kubectl --context core-neo-prd exec x -- ls",
	"kubectl --context core-neo-prd scale deploy/x --replicas=0",
	"kubectl config use-context core-neo-prd && kubectl delete pod x",
	"argocd app sync payment --server argocd-prd.example.com",
	"ARGOCD_SERVER=argocd-prd.example.com argocd app sync payment",
	"aws eks create-access-entry --cluster-name core-eks-abc-prd --profile p",
	"aws secretsmanager put-secret-value --secret-id prd/core/x --secret-string y --profile p",
	"aws rds reboot-db-instance --db-instance-identifier x --profile my-prd",
	"AWS_PROFILE=my-prd aws rds reboot-db-instance --db-instance-identifier x",
	"aws s3 cp a.txt s3://bucket-prd/a.txt",
	"aws s3 cp s3://bucket-uat/a.txt s3://bucket-prd/a.txt",
	"psql -h rds-core-abc-prd.example.com -d core -c 'UPDATE t SET a=1'",
	"PGHOST=rds-aux-abc-prd.example.com psql -c \"delete from t\"",
	"PGHOST=\"$(jq -r .rds.host <<<\"$JSON\")\" psql -c 'delete from t' # prd/core/payment",
	"psql postgres://u@rds-core-abc-prd.example.com/core <<'E'\nDROP TABLE t;\nE",
	"echo 'TRUNCATE t' | psql -h rds-core-abc-prd.example.com",
	"psql -h rds-core-abc-prd.example.com -f write.sql",
	"psql -h rds-core-abc-prd.example.com -f missing.sql",
	"\"$CORE_SKILL_DIR/scripts/pg-from-secret\" --context core-neo-prd --secret s --psql -- -c 'UPDATE t SET a=1'",
	"curl -X POST https://core.prd.example.com/kafbat-ui/api/clusters/x/topics",
	"curl -XDELETE https://core.prd.example.com/kafbat-ui/api/x",
	"curl https://core.prd.example.com/v1/x -d '{}'",
	"kcat -P -b b-1.kafka-prd.example.com:9098 -t t",
	"kafka-topics --bootstrap-server b-1.kafka-prd.example.com:9098 --delete --topic t",
]);
cases("Production write, current context", "deny", work, ["kubectl delete pod x"], onProduction);

cases("Production read", "allow", work, [
	"kubectl --context core-neo-prd get pods -n core-systems",
	"kubectl --context core-neo-prd logs deploy/x --since=15m",
	"kubectl --context core-neo-prd auth can-i delete pods",
	"kubectl --context core-neo-prd rollout status deploy/x",
	"kubectl config use-context core-neo-prd",
	"aws eks update-kubeconfig --name core-eks-abc-prd --profile p --alias core-neo-prd",
	"aws sts get-caller-identity --profile my-prd",
	"aws sso login --profile my-prd",
	"aws rds generate-db-auth-token --hostname rds-core-abc-prd.example.com --profile my-prd",
	"aws secretsmanager get-secret-value --secret-id prd/core/x --profile my-prd",
	"aws s3 cp s3://bucket-prd/a.txt a.txt",
	"psql -h rds-core-abc-prd.example.com -c \"SELECT updated_at, 'delete me' FROM t LIMIT 5\"",
	"psql -h rds-core-abc-prd.example.com -c '\\dt'",
	"psql -h rds-core-abc-prd.example.com -f read.sql",
	"\"$CORE_SKILL_DIR/scripts/pg-from-secret\" --context core-neo-prd --secret s --psql -- -c 'SELECT 1;'",
	"curl -s https://core.prd.example.com/kafbat-ui/api/clusters",
	"curl -X POST https://opensearch.prd.example.com/console-log/_search -d '{}'",
	"kcat -C -b b-1.kafka-prd.example.com:9098 -t t -c 1",
	"argocd app get payment --server argocd-prd.example.com",
]);

cases("SIT, UAT, or unnamed write", "allow", work, [
	"kubectl --context core-neo-uat delete pod x -n core-systems",
	"kubectl --context core-neo delete pod x -n core-systems",
	"kubectl --context core-neo-uat scale deploy/product-service --replicas=0",
	"kubectl --context \"$CTX\" delete pod x",
	"argocd app sync payment --server argocd-uat.example.com",
	"argocd app sync payment",
	"aws eks create-access-entry --cluster-name core-eks-abc-uat --profile p",
	"aws rds reboot-db-instance --db-instance-identifier rds-core-abc-sit --profile p",
	"aws rds reboot-db-instance --db-instance-identifier \"$DB\" --profile p",
	"aws s3 cp a.txt s3://bucket-uat/a.txt",
	"psql -h rds-core-abc-uat.example.com -d uat_core -c 'UPDATE t SET a=1'",
	"psql -h rds-core-abc-sit.example.com -d sit_core -c 'insert into t values (1)'",
	"PGHOST=\"$(jq -r .rds.host <<<\"$JSON\")\" psql -c 'delete from t'",
	"psql -h rds-core-abc-uat.example.com -f missing.sql",
	"\"$CORE_SKILL_DIR/scripts/pg-from-secret\" --context core-neo-uat --secret s --psql -- -c 'UPDATE t SET a=1'",
	"curl -X POST https://core.sit.example.com/v1/x -d '{}'",
	"curl -XDELETE https://core.uat.example.com/kafbat-ui/api/x",
	"kcat -P -b b-1.kafka-uat.example.com:9098 -t t",
	"kafka-topics --bootstrap-server b-1.kafka-sit.example.com:9098 --delete --topic t",
	"psql -h localhost -d core_prd -c 'DELETE FROM t'",
]);
cases("UAT write, current context", "allow", work, ["kubectl delete pod x"], onUat);
cases("UAT write, skill profile", "allow", work, ["aws rds reboot-db-instance --db-instance-identifier x --profile acme"], {
	NEO_UAT_CORE_AWS_PROFILE: "acme",
});

cases("Production migration", "deny", work, [
	"make migration-down PG_HOST=rds-core-abc-prd.example.com",
	"PG_HOST=rds-core-abc-prd.example.com make migration-up",
	"make -C svc migrate-down-one DB_HOST=db.prod.internal",
	"export PG_HOST=db.prd.internal; make migration-down",
	"PG_HOST=db.uat.internal DB_HOST=db.prd.internal make migration-down",
	"make migration-down PG_HOST=10.0.0.5 PG_DB=core_prd",
	"make migration-up PG_HOST=10.0.0.5 PG_DB=core_prd",
	"migrate -path m -database 'postgres://u:p@db.prd.internal:5432/x?sslmode=disable' down 1",
	"migrate -path m -database postgres://u@10.0.0.5/core_prd up",
	"go run -tags postgres github.com/golang-migrate/migrate/v4/cmd/migrate -path m -database postgres://u@db.prd.internal/x down -all",
	"go tool -modfile=tools/golang-migrate/go.mod migrate -path m -database postgres://u@db.prd.internal/x drop",
]);
cases("migration elsewhere", "allow", work, [
	"make migration-down",
	"make migration-down PG_HOST=localhost",
	"make migration-down PG_HOST=rds-core-abc-sit.example.com",
	"PG_HOST=rds-core-abc-uat.example.com make migration-down",
	"PG_HOST=rds-core-abc-uat.example.com make migration-up",
	"PG_HOST=10.0.0.5 make migration-down",
	"make migration-down PG_HOST=$H",
	"migrate -path m -database postgres://u@rds-core-abc-uat.example.com/x down 1",
	"migrate -path m -database postgres://u:p@localhost:5432/core_prd down 1",
]);

test("a makefile env file that points to Production blocks migrate-down", () => {
	const dir = path.join(work, "envfile");
	fs.mkdirSync(dir);
	fs.writeFileSync(path.join(dir, "Makefile"), "ENV_FILE ?= .env\ninclude $(ENV_FILE)\n");
	fs.writeFileSync(path.join(dir, ".env"), "DB_HOST=db.prd.internal\n");
	assert.equal(decide("make migrate-down", dir), "deny");
	fs.writeFileSync(path.join(dir, ".env"), "DB_HOST=db.uat.internal\n");
	assert.equal(decide("make migrate-down", dir), "allow");
	fs.writeFileSync(path.join(dir, ".env.prd"), "DB_HOST=10.0.0.5\n");
	assert.equal(decide("make migrate-down ENV_FILE=.env.prd", dir), "deny");
});

test("asks when the command cannot be read", () => {
	assert.equal(decide(`psql -h localhost -f ${work}`, work), "ask");
});

test("ignores events without a command", () => {
	const run = spawnSync(process.execPath, [guard], { input: '{"tool_name":"Read","tool_input":{}}', encoding: "utf8" });
	assert.equal(run.status, 0);
	assert.equal(run.stdout, "");
});

test("hooks.json runs the guard on every shell command", () => {
	const root = path.resolve(__dirname, "..");
	const config = JSON.parse(fs.readFileSync(path.join(root, "hooks", "hooks.json"), "utf8"));
	const [group] = config.hooks.PreToolUse;
	assert.equal(group.matcher, "Bash|Monitor");
	const command = group.hooks[0].command.replaceAll("${CLAUDE_PLUGIN_ROOT}", root);
	const run = spawnSync("bash", ["-c", command], {
		input: JSON.stringify({ tool_name: "Bash", tool_input: { command: "git push origin main" }, cwd: onFix }),
		encoding: "utf8",
	});
	assert.match(run.stdout, /"permissionDecision":"deny"/);
});

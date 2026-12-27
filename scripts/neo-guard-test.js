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

/** The bindings of one environment skill, so that this file repeats no account or cluster name. */
function skill(name) {
	const text = fs.readFileSync(path.resolve(__dirname, "..", "skills", name, "SKILL.md"), "utf8");
	return Object.fromEntries([...text.matchAll(/^([A-Z_]+)=(\S+)$/gm)].map((match) => [match[1], match[2]]));
}

const UAT = skill("neo-core-uat");
const SIT = skill("neo-core-sit");
const clusterId = (bindings) => bindings.CLUSTER.split("-")[2];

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
const kubeconfig = path.join(work, "kubeconfig");
fs.writeFileSync(kubeconfig, "apiVersion: v1\ncurrent-context: core-neo-uat\n");

function decide(command, cwd, env = {}) {
	const run = spawnSync(process.execPath, [guard], {
		input: JSON.stringify({ hook_event_name: "PreToolUse", tool_name: "Bash", tool_input: { command }, cwd }),
		env: { PATH: process.env.PATH, HOME: work, KUBECONFIG: kubeconfig, ...env },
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
	"git push --all origin",
	"git push --mirror origin",
	"git push origin uat",
	"git push -f origin refs/tags/prd",
	"git push origin HEAD:refs/tags/uat",
	"git push origin :refs/tags/uat",
	"git push --delete origin prd",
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
	"glab api -X POST 'projects/1/repository/tags?tag_name=uat&ref=main'",
	"glab api projects/1/repository/tags -f tag_name=prd -f ref=main",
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
	"cat > note.md <<'E'\ngit push origin main\nkubectl --context core-neo-uat delete pod x\nE",
	"# git push origin main",
	"glab mr create --target-branch develop --source-branch fix/x",
	"glab api projects/1/repository/tags",
	"make test-short",
]);
cases("repo outside Neo", "allow", github, ["git push", "git push origin main", "git push origin main --tags"]);
cases("personal repo on the same host", "allow", personal, ["git push origin main"]);

cases("UAT or Production write", "deny", work, [
	`aws rds reboot-db-instance --db-instance-identifier core-${clusterId(UAT)} --profile p`,
	`kubectl --context arn:aws:eks:ap-southeast-7:${skill("neo-aux-uat").EXPECTED_ACCOUNT}:cluster/c delete pod x`,
	"kubectl --context core-neo-uat delete pod x -n core-systems",
	"kubectl delete pod x --context=aux-neo-uat",
	"kubectl delete pod x",
	"CTX=core-neo-uat; kubectl --context \"$CTX\" rollout restart deploy/x",
	"kubectl --context core-neo-uat exec x -- ls",
	`kubectl --context arn:aws:eks:ap-southeast-7:${UAT.EXPECTED_ACCOUNT}:cluster/c apply -f x.yaml`,
	"kubectl --context core-neo-prd scale deploy/x --replicas=0",
	`argocd app sync payment --server argocd-abc-${UAT.EXPECTED_ACCOUNT}.eks-capabilities.ap-southeast-7.amazonaws.com`,
	"aws eks create-access-entry --cluster-name core-eks-abc-uat --profile p",
	"aws secretsmanager put-secret-value --secret-id uat/core/x --secret-string y --profile my-uat",
	"aws s3 cp a.txt s3://bucket-uat/a.txt",
	"psql -h rds-core-abc-uat.cluster-x.rds.amazonaws.com -d uat_core -c 'UPDATE t SET a=1'",
	"PGHOST=rds-aux-abc-uat.x.rds.amazonaws.com psql -c \"delete from t\"",
	"psql postgres://u@rds-core-abc-uat.x/uat_core <<'E'\nDROP TABLE t;\nE",
	"echo 'TRUNCATE t' | psql -h rds-core-abc-uat.x",
	"psql -h rds-core-abc-uat.x -f write.sql",
	"psql -h rds-core-abc-uat.x -f missing.sql",
	"curl -X POST https://core.uat.awesome-poc-th.com/kafbat-ui/api/clusters/kafka-uat/topics",
	"curl -XDELETE https://core.uat.awesome-poc-th.com/kafbat-ui/api/x",
	"curl https://core.uat.awesome-poc-th.com/v1/x -d '{}'",
	`kcat -P -b b-1.${UAT.KAFKA_BROKER}.x:9098 -t t`,
	`kafka-topics --bootstrap-server b-1.${UAT.KAFKA_BROKER}.x:9098 --delete --topic t`,
	"PG_HOST=rds-core-abc-uat.x make migration-up",
]);
cases("UAT profile known only from the environment", "deny", work, ["aws rds reboot-db-instance --db-instance-identifier x --profile acme"], {
	NEO_UAT_CORE_AWS_PROFILE: "acme",
});

cases("UAT read", "allow", work, [
	"kubectl --context core-neo-uat get pods -n core-systems",
	"kubectl --context core-neo-uat logs deploy/x --since=15m",
	"kubectl --context core-neo-uat auth can-i delete pods",
	"kubectl --context core-neo-uat rollout status deploy/x",
	"kubectl config use-context core-neo-uat",
	"aws eks update-kubeconfig --name core-eks-abc-uat --profile p --alias core-neo-uat",
	"aws sts get-caller-identity --profile my-uat",
	"aws sso login --profile my-uat",
	"aws rds generate-db-auth-token --hostname rds-core-abc-uat.x --profile my-uat",
	"aws secretsmanager get-secret-value --secret-id uat/core/x --profile my-uat",
	"aws s3 cp s3://bucket-uat/a.txt a.txt",
	"psql -h rds-core-abc-uat.x -c \"SELECT updated_at, 'delete me' FROM t LIMIT 5\"",
	"psql -h rds-core-abc-uat.x -c '\\dt'",
	"psql -h rds-core-abc-uat.x -f read.sql",
	"curl -s https://core.uat.awesome-poc-th.com/kafbat-ui/api/clusters",
	"curl -X POST https://opensearch.uat.awesome-poc-th.com/console-uat-log/_search -d '{}'",
	`kcat -C -b b-1.${UAT.KAFKA_BROKER}.x:9098 -t t -c 1`,
	`argocd app get payment --server argocd-abc-${UAT.EXPECTED_ACCOUNT}.x`,
]);

cases("SIT write", "ask", work, [
	`aws rds reboot-db-instance --db-instance-identifier core-${clusterId(SIT)} --profile p`,
	`kubectl --context arn:aws:eks:ap-southeast-7:${SIT.EXPECTED_ACCOUNT}:cluster/c delete pod x`,
	`kcat -P -b b-1.${skill("neo-aux-sit").KAFKA_BROKER}.x:9098 -t t`,
	"kubectl --context core-neo delete pod x -n core-systems",
	"kubectl --context aux-neo rollout restart deploy/x",
	"psql -h rds-core-abc-sit.x -d sit_core -c 'insert into t values (1)'",
	"PGHOST=\"$(jq -r .rds.host <<<\"$JSON\")\" psql -c 'delete from t' # sit/core/payment",
	"aws rds reboot-db-instance --db-instance-identifier rds-core-abc-sit --profile p",
	"curl -X POST https://core.sit.awesome-poc-th.com/v1/x -d '{}'",
	"\"$CORE_SKILL_DIR/scripts/pg-from-secret\" --context core-neo --secret s --psql -- -c 'UPDATE t SET a=1'",
	"PG_HOST=rds-core-abc-sit.x make migration-up",
]);
cases("write to an unknown target", "ask", work, ["kubectl --context \"$CTX\" delete pod x"]);
cases("SIT read", "allow", work, [
	"kubectl --context core-neo get pods",
	"kubectl --context \"$CTX\" get pods",
	"psql -h rds-core-abc-sit.x -c 'select 1'",
	"\"$CORE_SKILL_DIR/scripts/pg-from-secret\" --context core-neo --secret s --psql -- -c 'SELECT 1;'",
]);

cases("migration down outside localhost", "deny", work, [
	"make migration-down PG_HOST=rds-core-abc-sit.x",
	"PG_HOST=10.0.0.5 make migration-down",
	"make -C svc migrate-down-one DB_HOST=db.internal",
	"export PG_HOST=db.internal; make migration-down",
	"make migration-down PG_HOST=$H",
	"migrate -path m -database 'postgres://u:p@db.internal:5432/x?sslmode=disable' down 1",
	"go run -tags postgres github.com/golang-migrate/migrate/v4/cmd/migrate -path m -database postgres://u@db.internal/x down -all",
	"go tool -modfile=tools/golang-migrate/go.mod migrate -path m -database postgres://u@db.internal/x drop",
]);
cases("local database and cluster", "allow", work, [
	"make migration-down",
	"make migration-down PG_HOST=localhost",
	"make migration-up",
	"migrate -path m -database 'postgres://u:p@localhost:5432/x' down 1",
	"psql -h localhost -d sit_core -c 'DELETE FROM t'",
	"psql postgres://postgres:postgres@127.0.0.1:5432/sit_core -c 'DROP TABLE t'",
	"kubectl --context kind-local delete pod x",
	"curl -X POST http://localhost:8080/v1/x -d '{}'",
	"aws s3 cp a.txt s3://mine/a.txt --profile personal",
]);

test("a makefile env file that points away from localhost blocks migrate-down", () => {
	const dir = path.join(work, "envfile");
	fs.mkdirSync(dir);
	fs.writeFileSync(path.join(dir, "Makefile"), "ENV_FILE ?= .env\ninclude $(ENV_FILE)\n");
	fs.writeFileSync(path.join(dir, ".env"), "DB_HOST=db.internal\n");
	assert.equal(decide("make migrate-down", dir), "deny");
	fs.writeFileSync(path.join(dir, ".env"), "DB_HOST=localhost\n");
	assert.equal(decide("make migrate-down", dir), "allow");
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

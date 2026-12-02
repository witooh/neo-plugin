"""Run: python3 test_explain.py (needs node; no Docker). Builds the bundled example and proves each check can go red."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ASSETS = Path(__file__).resolve().parent
EX = ASSETS / "example"
sys.path.insert(0, str(ASSETS))
import schema_dump  # noqa: E402

REPO = {
    "docs/README.md": "x\n",
    "go.mod": "module parcel\nrequire github.com/segmentio/kafka-go v0.4.0\n",
    "docker-compose.yml": "services:\n  db:\n    image: postgres:17-alpine\n",
    "cmd/api/main.go": "package main\n",
    "cmd/expire/main.go": "package main\n",
    "migrations/000001_a.up.sql": "SELECT 1;\n",
    "internal/router/router.go": 'package router\n\nfunc RegisterParcel(r R) {\n\tr.POST("/parcels", h)\n\tr.GET("/parcels/:id", h)\n\tr.GET("/health", h)\n}\n',
    "internal/eventbus/publisher.go": "package eventbus\n\nfunc Publish() {\n\tx()\n}\n",
    "internal/usecase/create_parcel/exec.go":
        "package create_parcel\n\n\tif in.WeightG > 20000 {\n\t\treturn nil, domain.ErrTooHeavy\n\t}\n\n\trepo.Save()\n\tbus.Publish()\n",
    "internal/usecase/expire_parcels/exec.go": "package expire_parcels\n",
}


class Case(unittest.TestCase):
    def setUp(self):
        self.ws = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.ws, True)
        self.repo = self.ws / "parcel-service"
        for rel, text in REPO.items():
            p = self.repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        gw = self.ws / "gateway-repo" / "httproute-parcel.yaml"
        gw.parent.mkdir()
        gw.write_text("x\n", encoding="utf-8")
        self.data = json.loads((EX / "data.json").read_text(encoding="utf-8"))
        self.schema = json.loads((EX / "schema.json").read_text(encoding="utf-8"))
        self.snips = (EX / "snippets.txt").read_text(encoding="utf-8")
        self.page = self.ws / "page.html"

    def run_(self, *cmd):
        r = subprocess.run([str(c) for c in cmd], text=True, capture_output=True)
        return r.returncode, r.stdout + r.stderr

    def build(self, schema=True):
        for name, obj in (("data.json", self.data), ("schema.json", self.schema)):
            (self.ws / name).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        (self.ws / "snippets.txt").write_text(self.snips, encoding="utf-8")
        extra = ["--schema", self.ws / "schema.json"] if schema else []
        return self.run_(sys.executable, "-B", ASSETS / "build.py", self.ws / "data.json", *extra,
                         "--snippets", self.ws / "snippets.txt", "--out", self.page)

    def check(self):
        code, out = self.build()
        self.assertEqual(code, 0, out)
        return self.run_(sys.executable, "-B", ASSETS / "explaincheck.py", self.page, "--repo", self.repo)

    def build_fails(self, text, **kw):
        code, out = self.build(**kw)
        self.assertEqual(code, 1, out)
        self.assertIn(text, out)
        self.assertFalse(self.page.exists())

    def check_fails(self, text):
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn(text, out)

    def step(self, i):
        return self.data["flows"]["list"][0]["steps"][i]


class Example(Case):
    def test_passes(self):
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("PASS: 0 error(s)", out)
        self.assertIn("1 verified excerpt(s)", out)
        self.assertNotIn("WARN", out)
        self.assertNotIn("NOTE", out)

    def test_without_database_or_glossary(self):
        del self.data["db"], self.data["glossary"]
        code, out = self.build(schema=False)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.run_("node", ASSETS / "smoke.js", self.page)[0], 0)

    def test_script_text_cannot_break_out(self):
        self.step(1)["b"] = "<p>a <code>&lt;/script&gt;</code> b</p>"
        self.snips += "\n@@ x\n</script><!-- -->\n"
        self.step(4)["c"] = "x"
        code, out = self.check()
        self.assertEqual(code, 0, out)


class BuildRed(Case):
    def test_table_missing_from_data(self):
        del self.data["db"]["tables"]["parcel_events"]
        self.build_fails("db.tables[parcel_events]: in schema.json but not described")

    def test_table_missing_from_schema(self):
        self.data["db"]["tables"]["ghost"] = {"d": "x", "w": "x"}
        self.build_fails("db.tables[ghost]: not in schema.json")

    def test_note_for_unknown_column(self):
        self.data["db"]["tables"]["parcels"]["notes"]["nope"] = "x"
        self.build_fails("unknown column 'nope'")

    def test_schema_required(self):
        self.build_fails("--schema was not given", schema=False)

    def test_step_without_file(self):
        del self.step(1)["file"]
        self.build_fails("no file reference")

    def test_unknown_lane(self):
        self.step(1)["t"] = "ZZ"
        self.build_fails("lane 'ZZ' not in this flow's lanes")

    def test_unknown_snippet(self):
        self.step(0)["c"] = "nope"
        self.build_fails("snippet 'nope' not found")

    def test_flow_not_linked(self):
        self.data["caps"]["groups"][1]["rows"][0]["flows"] = []
        self.build_fails("flows[expire]: not linked from any caps row")

    def test_edge_right_to_left(self):
        self.data["arch"]["edges"].append({"from": "pg", "to": "api"})
        self.build_fails("edges go left to right")

    def test_node_without_edge(self):
        del next(n for n in self.data["arch"]["nodes"] if n["id"] == "cache")["dash"]
        self.build_fails("no edge touches this node")

    def test_unbalanced_html(self):
        self.step(0)["b"] = "<p>x"
        self.build_fails("unclosed <p>")


class CheckRed(Case):
    def test_missing_path(self):
        self.step(1)["file"] = ["internal/nope.go"]
        self.check_fails("no such path 'internal/nope.go'")

    def test_line_outside_file(self):
        self.step(1)["file"] = ["cmd/api/main.go:99"]
        self.check_fails("is outside the file")

    def test_prose_line_outside_file(self):
        self.data["flows"]["list"][0]["warn"][0]["b"] = "<p><code>cmd/api/main.go:99</code></p>"
        self.check_fails("is outside the file")

    def test_prose_path_is_noted(self):
        self.step(1)["b"] = "<p><code>internal/nope.go</code></p>"
        self.assertIn("no such path 'internal/nope.go' in prose", self.check()[1])

    def test_missing_symbol(self):
        self.step(1)["file"] = ["cmd/api/main.go (Nope)"]
        self.check_fails("'Nope' does not appear")

    def test_excerpt_drift(self):
        self.snips = self.snips.replace("20000", "30000")
        self.check_fails("line is not in internal/usecase/create_parcel/exec.go:3-6")

    def test_kafka_missing_from_diagram_is_noted(self):
        self.data["arch"]["nodes"] = [n for n in self.data["arch"]["nodes"] if n["id"] != "kafka"]
        self.data["arch"]["edges"] = [e for e in self.data["arch"]["edges"] if e["to"] != "kafka"]
        self.assertIn("no arch node mentions Kafka", self.check()[1])

    def test_route_missing_from_caps_is_noted(self):
        del self.data["caps"]["groups"][0]["rows"][1]
        self.assertIn("routes: 2 registration(s) in Go without health checks, 1 distinct in caps", self.check()[1])

    def test_view_not_mentioned_warns(self):
        self.schema["meta"]["views"] = ["v_waiting"]
        self.assertIn("view 'v_waiting' is not mentioned", self.build()[1])

    def test_overlong_label_warns(self):
        self.step(0)["l"] = "POST /v1/a/very/long/path/that/does/not/fit/the/arrow"
        self.assertIn("WARN layout: create step 1", self.check()[1])


class Shorten(unittest.TestCase):
    def test_constraints(self):
        for raw, want in (
            ("CHECK (((n >= 100) AND (n <= 599)))", "CHECK ((n >= 100) AND (n <= 599))"),
            ("CHECK ((rate >= (0)::numeric))", "CHECK (rate >= 0)"),
            ("CHECK (((s)::text = ANY ((ARRAY['A'::character varying, 'B'::character varying])::text[])))", "CHECK (s IN ('A', 'B'))"),
            ("CHECK ((s = ANY (ARRAY['A'::text, 'B'::text])))", "CHECK (s IN ('A', 'B'))"),
            ("((s)::text = 'ACTIVE'::text)", "s = 'ACTIVE'"),
            ("UNIQUE (a, b)", "UNIQUE (a, b)"),
        ):
            self.assertEqual(schema_dump.short_def(raw), want)

    def test_types(self):
        self.assertEqual(schema_dump.short_type("character varying(20)"), "varchar(20)")
        self.assertEqual(schema_dump.short_type("timestamp(3) with time zone"), "timestamptz(3)")
        self.assertEqual(schema_dump.short_type("time without time zone"), "time")


if __name__ == "__main__":
    unittest.main()

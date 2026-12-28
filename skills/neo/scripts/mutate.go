// Breaks the Go code that a branch changed, one point at a time, and reports the points that no test notices.
// Usage, from the root of a Go module: mutate <base-ref> <seconds>
// It writes no file in the module: each broken file reaches the compiler through go test -overlay.
package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"sort"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
)

type point struct {
	file, function, change string
	line, start, end       int
	replacement            string
	own, importers         []string
	result                 string
}

type pkg struct {
	ImportPath, Dir string

	TestGoFiles, XTestGoFiles, Imports, TestImports, XTestImports []string
}

const (
	noticed   = "noticed"
	survived  = "survived"
	invalid   = "invalid"
	untested  = "untested"
	unchecked = "unchecked"
)

var (
	generated = regexp.MustCompile(`(?m)^// Code generated .* DO NOT EDIT\.$`)
	hunk      = regexp.MustCompile(`^@@ -\S+ \+(\d+)(?:,(\d+))? @@`)
	logging   = regexp.MustCompile(`(?i)^(slog|log|logger|logx|zap)\b`)
	outcome   = regexp.MustCompile(`^(?:(ok  )|FAIL)\t(\S+)(.*failed\])?`)
	failure   = regexp.MustCompile(`^--- FAIL: (\S+)`)
	timeout   = regexp.MustCompile(`^panic: test (timed out after \S+)`)
	swaps     = map[token.Token]token.Token{
		token.EQL: token.NEQ, token.NEQ: token.EQL,
		token.LSS: token.LEQ, token.LEQ: token.LSS, token.GTR: token.GEQ, token.GEQ: token.GTR,
		token.LAND: token.LOR, token.LOR: token.LAND,
		token.ADD: token.SUB, token.SUB: token.ADD, token.MUL: token.QUO, token.QUO: token.MUL,
	}
)

func main() {
	seconds, err := strconv.Atoi(os.Args[2])
	check(err)
	points := findPoints(changedLines(os.Args[1]))
	if len(points) == 0 {
		fmt.Println("PASS mutation no changed code to break")
		return
	}
	start := time.Now()
	failing := runAll(points, time.Duration(seconds)*time.Second)
	print(points, failing, time.Since(start))
}

func check(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(2)
	}
}

func output(name string, args ...string) string {
	out, err := exec.Command(name, args...).Output()
	var failed *exec.ExitError
	if errors.As(err, &failed) {
		err = fmt.Errorf("%s %s: %s", name, strings.Join(args, " "), failed.Stderr)
	}
	check(err)
	return string(out)
}

func changedLines(base string) map[string]map[int]bool {
	changed := map[string]map[int]bool{}
	var file string
	for _, line := range strings.Split(output("git", "diff", "-U0", "--no-color", "--no-ext-diff", "--diff-filter=AMR", base, "HEAD", "--", "*.go", ":!*_test.go"), "\n") {
		if name, ok := strings.CutPrefix(line, "+++ b/"); ok {
			file = name
			changed[file] = map[int]bool{}
		} else if match := hunk.FindStringSubmatch(line); match != nil {
			first, _ := strconv.Atoi(match[1])
			count := 1
			if match[2] != "" {
				count, _ = strconv.Atoi(match[2])
			}
			for n := first; n < first+count; n++ {
				changed[file][n] = true
			}
		}
	}
	return changed
}

func findPoints(changed map[string]map[int]bool) []*point {
	var points []*point
	for file, lines := range changed {
		source, err := os.ReadFile(file)
		check(err)
		if !generated.Match(source) {
			points = append(points, pointsIn(file, source, lines)...)
		}
	}
	return spread(points)
}

func pointsIn(file string, source []byte, lines map[int]bool) []*point {
	files := token.NewFileSet()
	tree, err := parser.ParseFile(files, file, source, parser.SkipObjectResolution)
	check(err)
	var points []*point
	function := "package level"
	offset := func(pos token.Pos) int { return files.Position(pos).Offset }
	add := func(start, end int, pos token.Pos, replacement, change string) {
		if line := files.Position(pos).Line; lines[line] {
			points = append(points, &point{file: file, function: function, line: line, start: start, end: end, replacement: replacement, change: change})
		}
	}
	replace := func(pos token.Pos, old, replacement string) {
		add(offset(pos), offset(pos)+len(old), pos, replacement, fmt.Sprintf("%s became %s", old, replacement))
	}
	remove := func(node ast.Node, comma bool) {
		start, end := offset(node.Pos()), offset(node.End())
		text, _, more := strings.Cut(string(source[start:end]), "\n")
		if more {
			text += " ..."
		}
		if rest := bytes.TrimLeft(source[end:], " \t\r\n"); comma && bytes.HasPrefix(rest, []byte(",")) {
			end = len(source) - len(rest) + 1
		}
		add(start, end, node.Pos(), "", "removed "+text)
	}
	visit := func(node ast.Node) bool {
		switch node := node.(type) {
		case *ast.ImportSpec, *ast.Field, *ast.ArrayType:
			return false
		case *ast.BinaryExpr:
			if swap, ok := swaps[node.Op]; ok {
				replace(node.OpPos, node.Op.String(), swap.String())
			}
		case *ast.BasicLit:
			if value, err := strconv.ParseInt(node.Value, 0, 64); err == nil && node.Kind == token.INT {
				replace(node.Pos(), node.Value, strconv.FormatInt(value+1, 10))
			}
		case *ast.Ident:
			if node.Name == "true" || node.Name == "false" {
				replace(node.Pos(), node.Name, strconv.FormatBool(node.Name == "false"))
			}
		case *ast.CompositeLit:
			for _, element := range node.Elts {
				if _, ok := element.(*ast.KeyValueExpr); ok {
					remove(element, true)
				}
			}
		case *ast.ExprStmt:
			if logging.Match(source[offset(node.Pos()):]) {
				return false
			}
			remove(node, false)
		case *ast.AssignStmt:
			if _, ok := node.Lhs[0].(*ast.SelectorExpr); ok && node.Tok == token.ASSIGN {
				remove(node, false)
			}
		}
		return true
	}
	for _, declaration := range tree.Decls {
		function = "package level"
		if declared, ok := declaration.(*ast.FuncDecl); ok {
			function = declared.Name.Name
		}
		ast.Inspect(declaration, visit)
	}
	return points
}

// spread puts the first point of every function before the second point of any, so a time limit leaves
// no function out while another one is covered in full.
func spread(points []*point) []*point {
	turn := map[*point]int{}
	seen := map[string]int{}
	sort.SliceStable(points, func(a, b int) bool {
		return points[a].file < points[b].file || points[a].file == points[b].file && points[a].start < points[b].start
	})
	for _, p := range points {
		key := p.file + " " + p.function
		turn[p] = seen[key]
		seen[key]++
	}
	sort.SliceStable(points, func(a, b int) bool { return turn[points[a]] < turn[points[b]] })
	return points
}

// runAll sets the result of every point it has time for, and returns the packages whose tests cannot notice a break.
func runAll(points []*point, limit time.Duration) map[string]string {
	root, err := os.Getwd()
	check(err)
	packages := listPackages()
	all := map[string]bool{}
	for _, p := range points {
		p.own, p.importers = testers(filepath.Dir(filepath.Join(root, p.file)), packages)
		for _, name := range append(p.own, p.importers...) {
			all[name] = true
		}
	}
	ctx, cancel := context.WithTimeout(context.Background(), limit)
	defer cancel()
	failing := baseline(ctx, keys(all))
	work := make(chan *point)
	var workers sync.WaitGroup
	for range max(1, runtime.NumCPU()/2) {
		workers.Add(1)
		go func() {
			defer workers.Done()
			for p := range work {
				p.result = run(ctx, root, p, failing)
			}
		}()
	}
	for _, p := range points {
		if ctx.Err() == nil {
			work <- p
		}
	}
	close(work)
	workers.Wait()
	return failing
}

// baseline runs the tests on the unbroken code and returns the packages that do not pass, each with the reason.
// It leaves out -failfast, which would stop the other packages at the first failure.
func baseline(ctx context.Context, packages []string) map[string]string {
	failing := map[string]string{}
	if len(packages) == 0 {
		return failing
	}
	for _, name := range packages {
		failing[name] = "no result"
	}
	out, err := goTest(ctx, packages...)
	if err != nil {
		fmt.Fprintf(os.Stderr, "go test -short on the unbroken code:\n%s", out)
	}
	var reasons []string
	for _, line := range strings.Split(string(out), "\n") {
		if match := failure.FindStringSubmatch(line); match != nil {
			reasons = append(reasons, match[1]+" failed")
		} else if match := timeout.FindStringSubmatch(line); match != nil {
			reasons = []string{match[1]}
		} else if match := outcome.FindStringSubmatch(line); match != nil {
			switch {
			case match[1] != "":
				delete(failing, match[2])
			case match[3] != "":
				failing[match[2]] = "does not compile"
			case len(reasons) == 0:
				failing[match[2]] = "stopped before any test failed"
			default:
				failing[match[2]] = strings.Join(reasons, ", ")
			}
			reasons = nil
		}
	}
	return failing
}

func listPackages() []pkg {
	var packages []pkg
	decoder := json.NewDecoder(strings.NewReader(output("go", "list", "-e", "-json=ImportPath,Dir,TestGoFiles,XTestGoFiles,Imports,TestImports,XTestImports", "./...")))
	for {
		var p pkg
		if err := decoder.Decode(&p); err == io.EOF {
			return packages
		} else {
			check(err)
		}
		packages = append(packages, p)
	}
}

// testers returns the package itself, then the packages that import it, as far as they have tests.
func testers(dir string, packages []pkg) (own, importers []string) {
	var path string
	for _, p := range packages {
		if p.Dir == dir {
			path = p.ImportPath
		}
	}
	for _, p := range packages {
		if len(p.TestGoFiles)+len(p.XTestGoFiles) == 0 {
			continue
		}
		if p.ImportPath == path {
			own = append(own, path)
			continue
		}
		for _, imported := range append(append(p.Imports, p.TestImports...), p.XTestImports...) {
			if imported == path {
				importers = append(importers, p.ImportPath)
				break
			}
		}
	}
	return own, importers
}

func run(ctx context.Context, root string, p *point, failing map[string]string) string {
	if len(p.own)+len(p.importers) == 0 {
		return untested
	}
	own, importers := passing(p.own, failing), passing(p.importers, failing)
	if len(own)+len(importers) == 0 {
		return unchecked
	}
	path := filepath.Join(root, p.file)
	dir, err := os.MkdirTemp("", "neo-mutate")
	check(err)
	defer os.RemoveAll(dir)
	source, err := os.ReadFile(path)
	check(err)
	broken := filepath.Join(dir, "broken.go")
	check(os.WriteFile(broken, []byte(string(source[:p.start])+p.replacement+string(source[p.end:])), 0o600))
	overlay, err := json.Marshal(map[string]map[string]string{"Replace": {path: broken}})
	check(err)
	check(os.WriteFile(filepath.Join(dir, "overlay.json"), overlay, 0o600))
	for _, group := range [][]string{own, importers} {
		if len(group) == 0 {
			continue
		}
		if result := test(ctx, filepath.Join(dir, "overlay.json"), group); result != survived {
			return result
		}
	}
	return survived
}

func passing(packages []string, failing map[string]string) []string {
	var names []string
	for _, name := range packages {
		if failing[name] == "" {
			names = append(names, name)
		}
	}
	return names
}

func goTest(ctx context.Context, args ...string) ([]byte, error) {
	command := exec.CommandContext(ctx, "go", append([]string{"test", "-short", "-count=1", "-vet=off", "-timeout=30s"}, args...)...)
	command.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	command.Cancel = func() error { return syscall.Kill(-command.Process.Pid, syscall.SIGKILL) }
	return command.CombinedOutput()
}

func test(ctx context.Context, overlay string, packages []string) string {
	out, err := goTest(ctx, append([]string{"-overlay", overlay, "-failfast"}, packages...)...)
	switch {
	case ctx.Err() != nil:
		return ""
	case err == nil:
		return survived
	case bytes.Contains(out, []byte("[build failed]")):
		return invalid
	}
	return noticed
}

func print(points []*point, failing map[string]string, took time.Duration) {
	counts := map[string]int{}
	late := map[string]int{}
	blind := map[string]map[string]int{}
	var places []string
	missed := map[string][]string{}
	sort.SliceStable(points, func(a, b int) bool {
		return points[a].file < points[b].file || points[a].file == points[b].file && points[a].line < points[b].line
	})
	for _, p := range points {
		counts[p.result]++
		switch p.result {
		case "":
			late[p.file]++
		case unchecked, survived:
			for _, name := range append(p.own, p.importers...) {
				if failing[name] != "" {
					if blind[name] == nil {
						blind[name] = map[string]int{}
					}
					blind[name][p.file]++
				}
			}
		}
		if p.result == untested || p.result == survived {
			place := p.file + " in " + p.function
			if missed[place] == nil {
				places = append(places, place)
			}
			missed[place] = append(missed[place], fmt.Sprintf("line %d %s", p.line, p.change))
			if p.result == untested {
				missed[place] = []string{"no test runs this package"}
			}
		}
	}
	for _, place := range places {
		fmt.Printf("JUDGE survived %s: %s\n", place, strings.Join(missed[place], "; "))
	}
	total := len(points) - counts[invalid]
	done := total - counts[""] - counts[unchecked]
	alive := counts[survived] + counts[untested]
	var gaps string
	if len(late) > 0 {
		gaps += "; not covered in the time limit: " + list(late)
	}
	for _, name := range keys(blind) {
		gaps += fmt.Sprintf("; not checked by %s because it does not pass on the unbroken code (%s): %s", name, failing[name], list(blind[name]))
	}
	if gaps != "" {
		fmt.Printf("JUDGE mutation broke %d of %d points in %.0fs with go test -short, %d survived%s\n", done, total, took.Seconds(), alive, gaps)
		return
	}
	fmt.Printf("PASS mutation broke %d points in %.0fs with go test -short, %d survived\n", total, took.Seconds(), alive)
}

func list(files map[string]int) string {
	var names []string
	for _, file := range keys(files) {
		names = append(names, fmt.Sprintf("%s (%d)", file, files[file]))
	}
	return strings.Join(names, ", ")
}

func keys[V any](values map[string]V) []string {
	var names []string
	for name := range values {
		names = append(names, name)
	}
	sort.Strings(names)
	return names
}

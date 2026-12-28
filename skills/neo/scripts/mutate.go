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
	result                 string
}

type pkg struct {
	ImportPath, Dir string

	TestGoFiles, XTestGoFiles, Imports, TestImports, XTestImports []string
}

const (
	noticed  = "noticed"
	survived = "survived"
	invalid  = "invalid"
	untested = "untested"
)

var (
	generated = regexp.MustCompile(`(?m)^// Code generated .* DO NOT EDIT\.$`)
	hunk      = regexp.MustCompile(`^@@ -\S+ \+(\d+)(?:,(\d+))? @@`)
	logging   = regexp.MustCompile(`(?i)^(slog|log|logger|logx|zap)\b`)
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
	runAll(points, time.Duration(seconds)*time.Second)
	print(points, time.Since(start))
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

func runAll(points []*point, limit time.Duration) {
	root, err := os.Getwd()
	check(err)
	packages := listPackages()
	ctx, cancel := context.WithTimeout(context.Background(), limit)
	defer cancel()
	work := make(chan *point)
	var workers sync.WaitGroup
	for range max(1, runtime.NumCPU()/2) {
		workers.Add(1)
		go func() {
			defer workers.Done()
			for p := range work {
				p.result = run(ctx, root, p, packages)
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

func run(ctx context.Context, root string, p *point, packages []pkg) string {
	path := filepath.Join(root, p.file)
	own, importers := testers(filepath.Dir(path), packages)
	if len(own)+len(importers) == 0 {
		return untested
	}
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

func test(ctx context.Context, overlay string, packages []string) string {
	args := append([]string{"test", "-overlay", overlay, "-short", "-count=1", "-failfast", "-vet=off", "-timeout=30s"}, packages...)
	command := exec.CommandContext(ctx, "go", args...)
	command.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	command.Cancel = func() error { return syscall.Kill(-command.Process.Pid, syscall.SIGKILL) }
	out, err := command.CombinedOutput()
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

func print(points []*point, took time.Duration) {
	counts := map[string]int{}
	left := map[string]int{}
	var places []string
	missed := map[string][]string{}
	sort.SliceStable(points, func(a, b int) bool {
		return points[a].file < points[b].file || points[a].file == points[b].file && points[a].line < points[b].line
	})
	for _, p := range points {
		counts[p.result]++
		switch p.result {
		case "":
			left[p.file]++
		case untested, survived:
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
	done := total - counts[""]
	alive := counts[survived] + counts[untested]
	if counts[""] > 0 {
		var files []string
		for _, file := range keys(left) {
			files = append(files, fmt.Sprintf("%s (%d)", file, left[file]))
		}
		fmt.Printf("JUDGE mutation broke %d of %d points in %.0fs with go test -short, %d survived; not covered in the time limit: %s\n", done, total, took.Seconds(), alive, strings.Join(files, ", "))
		return
	}
	fmt.Printf("PASS mutation broke %d points in %.0fs with go test -short, %d survived\n", total, took.Seconds(), alive)
}

func keys[V any](values map[string]V) []string {
	var names []string
	for name := range values {
		names = append(names, name)
	}
	sort.Strings(names)
	return names
}

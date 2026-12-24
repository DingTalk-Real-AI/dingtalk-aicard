// Copyright 2026 Alibaba Group
// Licensed under the Apache License, Version 2.0.
package a2ui

import (
	"encoding/json"
	"fmt"
	"os"
	"reflect"
	"sort"
	"testing"
)

func TestCrossPlatformCoverageNestedHoverLinearDiagnostics(t *testing.T) {
	const count = 120
	s := referenceSnapshot{nodes: map[string]referenceNode{}}
	edges := map[string][]referenceEdge{}
	var ids []string
	for i := 0; i < count; i++ {
		id, next := fmt.Sprint(i), fmt.Sprint(i+1)
		ids = append(ids, id)
		node := map[string]any{"component": "Text"}
		if i+1 < count {
			node["hover"] = map[string]any{"content": next}
			edges[id] = []referenceEdge{{target: next}}
		}
		s.nodes[id] = referenceNode{component: node, location: "/" + id}
	}
	ds := checkModalSemantics(s, "s", ids, edges)
	if len(ds) != count-2 {
		t.Fatalf("expected one error per nested hover, got %d", len(ds))
	}
}

func TestCrossPlatformCoverageAicardReferencePreflightSharedCases(t *testing.T) {
	p := testProtocol(t)
	// Case names are English; some card text remains localized to cover Unicode payloads.
	data, err := os.ReadFile("testdata/preflight-references.json")
	if err != nil {
		t.Fatal(err)
	}
	var cases []struct {
		Name        string            `json:"name"`
		Messages    []json.RawMessage `json:"messages"`
		Mode        string            `json:"mode"`
		Valid       bool              `json:"valid"`
		Diagnostics []Diagnostic      `json:"diagnostics"`
	}
	if err = json.Unmarshal(data, &cases); err != nil {
		t.Fatal(err)
	}
	project := func(ds []Diagnostic) []string {
		keys := []string{}
		for _, d := range ds {
			keys = append(keys, d.Code+"|"+d.Severity+"|"+d.Pointer)
		}
		sort.Strings(keys)
		return keys
	}
	for _, tc := range cases {
		t.Run(tc.Name, func(t *testing.T) {
			raw, _ := json.Marshal(tc.Messages)
			r, err := p.Lint(raw, false, false)
			if err != nil || !r.Valid {
				t.Fatalf("Schema: %v %+v", err, r)
			}
			messages := []string{}
			for _, m := range tc.Messages {
				messages = append(messages, string(m))
			}
			result, err := p.Preflight(messages, tc.Mode)
			if err != nil || result["valid"] != tc.Valid {
				t.Fatalf("preflight: %v %+v", err, result)
			}
			if got := project(result["diagnostics"].([]Diagnostic)); !reflect.DeepEqual(got, project(tc.Diagnostics)) {
				t.Fatalf("diagnostics: got %v, want %v", got, tc.Diagnostics)
			}
			if tc.Mode == "new-card" && (p.CheckNewCard(messages) == nil) != tc.Valid {
				t.Fatal("preview entry point did not distinguish warnings from errors")
			}
		})
	}
}

func TestCrossPlatformCoverageAicardDeepReferenceGraph(t *testing.T) {
	p := testProtocol(t)
	nodes := []any{}
	for i := 0; i < 1500; i++ {
		id := fmt.Sprint(i)
		if i == 0 {
			id = "root"
		}
		nodes = append(nodes, map[string]any{"id": id, "component": "Column", "children": []any{fmt.Sprint(i + 1)}})
	}
	nodes = append(nodes, map[string]any{"id": "1500", "component": "Text", "text": "Last node"})
	s := referenceSnapshot{map[string]referenceNode{}, "/0/createSurface/surfaceId"}
	s.update(map[string]any{"components": nodes}, "/0/createSurface")
	if ds := p.checkReferences(s, "s"); len(ds) != 0 {
		t.Fatal(ds)
	}
}

func TestCrossPlatformCoverageAicardModalAndHoverContent(t *testing.T) {
	p := testProtocol(t)
	s := referenceSnapshot{nodes: map[string]referenceNode{}}
	nodes := []any{
		map[string]any{"id": "root", "component": "Modal", "trigger": "trigger", "content": "body", "hover": map[string]any{"content": "body"}},
		map[string]any{"id": "body", "component": "Modal", "trigger": "trigger", "content": "leaf", "hover": map[string]any{"content": "leaf"}},
		map[string]any{"id": "leaf", "component": "Text"},
	}
	for i := 0; i < 1500; i++ {
		id := fmt.Sprint(i)
		if i == 0 {
			id = "trigger"
		}
		child := fmt.Sprint(i + 1)
		if i == 1499 {
			child = "leaf"
		}
		nodes = append(nodes, map[string]any{"id": id, "component": "Row", "children": []any{child}})
	}
	s.update(map[string]any{"components": nodes}, "/card")
	if !validModalTrigger(s, "trigger") {
		t.Fatal("deep passive trigger rejected")
	}
	s.nodes["leaf"].component["action"] = map[string]any{}
	codes := map[string]bool{}
	for _, d := range p.checkReferences(s, "surface") {
		codes[d.Code] = true
	}
	for _, code := range []string{"modal.invalid_trigger", "modal.nested_modal", "hover.nested_overlay"} {
		if !codes[code] {
			t.Errorf("missing diagnostic %s", code)
		}
	}
}

func TestCrossPlatformCoverageAicardInvalidModalReferences(t *testing.T) {
	p := testProtocol(t)
	s := referenceSnapshot{nodes: map[string]referenceNode{}}
	for _, fields := range []map[string]any{
		{"component": "Text", "onLinkClick": "open"},
		{"component": "Row", "children": []any{}},
		{"component": "Column", "children": []any{3}},
		{"component": "Row", "children": []any{"trigger"}},
		{"component": "Button"},
	} {
		s.nodes["trigger"] = referenceNode{component: fields}
		if validModalTrigger(s, "trigger") {
			t.Fatalf("unexpected valid trigger: %v", fields)
		}
	}
	s.update(map[string]any{"components": []any{
		map[string]any{"id": "root", "component": "Modal", "trigger": "trigger", "content": "body", "hover": map[string]any{"content": "body"}},
		map[string]any{"id": "body", "component": "Column", "children": []any{"missing"}},
	}}, "/card")
	for _, d := range p.checkReferences(s, "surface") {
		if d.Code == "reference.dangling_child" {
			return
		}
	}
	t.Fatal("missing dangling child diagnostic")
}

func TestCrossPlatformCoverageModalRepeatedContent(t *testing.T) {
	s := referenceSnapshot{nodes: map[string]referenceNode{}}
	s.update(map[string]any{"components": []any{
		map[string]any{"id": "root", "component": "Modal", "content": "body"},
		map[string]any{"id": "body", "component": "Row", "children": []any{"child", "child"}},
		map[string]any{"id": "child", "component": "Modal"},
	}}, "/card")
	count := 0
	for _, d := range testProtocol(t).checkReferences(s, "surface") {
		if d.Code == "modal.nested_modal" {
			count++
		}
	}
	if count != 1 {
		t.Fatalf("duplicate content produced %d nested diagnostics", count)
	}
}

func TestCrossPlatformCoverageExtensionMetadata(t *testing.T) {
	p := testProtocol(t)
	for _, tt := range []struct {
		meta  string
		valid bool
	}{
		{`"opaque"`, true}, {`{"extensions":"custom"}`, true}, {`{"extensions":{"setData":{}}}`, false},
	} {
		data := fmt.Sprintf(`[{"version":"v1.0","updateComponents":{"surfaceId":"s","components":[{"component":"Text","id":"root","text":"hello","metadata":%s}]}}]`, tt.meta)
		r, err := p.Lint([]byte(data), false, false)
		if err != nil || r.Valid != tt.valid {
			t.Fatalf("%s: %v %+v", tt.meta, err, r.Diagnostics)
		}
	}
}

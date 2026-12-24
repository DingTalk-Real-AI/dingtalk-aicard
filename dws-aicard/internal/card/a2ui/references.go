// Copyright 2026 Alibaba Group
// Licensed under the Apache License, Version 2.0.
package a2ui

import (
	"fmt"
	"sort"
	"strings"
)

type referenceNode struct {
	component map[string]any
	location  string
}

type referenceSnapshot struct {
	nodes    map[string]referenceNode
	location string
}

type referenceEdge struct {
	target, location string
	template         bool
}

func (s *referenceSnapshot) update(body map[string]any, location string) []Diagnostic {
	ds := []Diagnostic{}
	seen := map[string]bool{}
	for i, raw := range array(body["components"]) {
		c := object(raw)
		id := str(c["id"])
		ptr := fmt.Sprintf("%s/components/%d", location, i)
		if seen[id] {
			ds = append(ds, Diagnostic{"reference.duplicate_component_id", "error", ptr + "/id",
				fmt.Sprintf("Component %s is defined twice in one message; replacing an ID across messages is valid", id), ""})
		}
		seen[id] = true
		s.nodes[id] = referenceNode{c, ptr}
	}
	return ds
}

func referenceSlots(node any, path []string, location string, visit func(any, string)) {
	if len(path) == 0 {
		visit(node, location)
		return
	}
	if path[0] == "[]" {
		for i, child := range array(node) {
			referenceSlots(child, path[1:], fmt.Sprintf("%s/%d", location, i), visit)
		}
	} else if child, ok := object(node)[path[0]]; ok {
		referenceSlots(child, path[1:], location+pointer(path[:1]), visit)
	}
}

// componentEdges keeps overlay and template placement identical across graph checks.
func (p *Protocol) componentEdges(component map[string]any, location string) []referenceEdge {
	var edges []referenceEdge
	for _, raw := range p.assets.ChildRefs[str(component["component"])] {
		ref := object(raw)
		referenceSlots(component, strings.Split(str(ref["path"]), "."), location, func(value any, ptr string) {
			if ref["kind"] == "id" {
				if child, ok := value.(string); ok {
					edges = append(edges, referenceEdge{child, ptr, false})
				}
			} else if ref["kind"] == "list" {
				switch v := value.(type) {
				case []any:
					for i, raw := range v {
						if child, ok := raw.(string); ok {
							edges = append(edges, referenceEdge{child, fmt.Sprintf("%s/%d", ptr, i), false})
						}
					}
				case map[string]any:
					if child, ok := v["componentId"].(string); ok {
						edges = append(edges, referenceEdge{child, ptr + "/componentId", true})
					}
				}
			}
		})
	}
	if content, ok := object(component["hover"])["content"].(string); ok {
		edges = append(edges, referenceEdge{content, location + "/hover/content", false})
	}
	return edges
}

// checkReferences checks the final reachable graph, without expanding templates or evaluating data.
func (p *Protocol) checkReferences(s referenceSnapshot, surfaceID string) []Diagnostic {
	if _, ok := s.nodes["root"]; !ok {
		return []Diagnostic{{"reference.missing_root", "error", s.location,
			fmt.Sprintf("Surface %s is missing the root component in its final snapshot", surfaceID), ""}}
	}
	edges := map[string][]referenceEdge{}
	hasOverlay := false
	for id, node := range s.nodes {
		if node.component["component"] == "Modal" || node.component["hover"] != nil {
			hasOverlay = true
		}
		edges[id] = p.componentEdges(node.component, node.location)
	}
	ds := []Diagnostic{}
	reachable := map[string]bool{}
	pending := []string{"root"}
	for len(pending) > 0 {
		id := pending[len(pending)-1]
		pending = pending[:len(pending)-1]
		if reachable[id] {
			continue
		}
		reachable[id] = true
		for _, edge := range edges[id] {
			if _, ok := s.nodes[edge.target]; !ok {
				ds = append(ds, Diagnostic{"reference.dangling_child", "error", edge.location,
					fmt.Sprintf("Surface %s references undefined child component %s", surfaceID, edge.target), ""})
			} else if !reachable[edge.target] {
				pending = append(pending, edge.target)
			}
		}
	}
	ids := []string{}
	for id := range reachable {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	ds = append(ds, checkStaticOwnership(s, surfaceID, edges)...)
	colors := map[string]int{}
	type frame struct {
		id   string
		next int
	}
	for _, start := range ids {
		if colors[start] != 0 {
			continue
		}
		colors[start] = 1
		stack := []frame{{start, 0}}
		for len(stack) > 0 {
			top := &stack[len(stack)-1]
			if top.next == len(edges[top.id]) {
				colors[top.id] = 2
				stack = stack[:len(stack)-1]
				continue
			}
			id := top.id
			edge := edges[id][top.next]
			top.next++
			if _, ok := s.nodes[edge.target]; edge.template || !ok {
				continue
			}
			if colors[edge.target] == 1 {
				ds = append(ds, Diagnostic{"reference.cycle", "error", edge.location,
					fmt.Sprintf("Surface %s has a static component-reference cycle: %s → %s", surfaceID, id, edge.target), ""})
			} else if colors[edge.target] == 0 {
				colors[edge.target] = 1
				stack = append(stack, frame{edge.target, 0})
			}
		}
	}
	reachableIDs := ids
	ids = nil
	for id := range s.nodes {
		if !reachable[id] {
			ids = append(ids, id)
		}
	}
	sort.Strings(ids)
	for _, id := range ids {
		ds = append(ds, Diagnostic{"reference.unreachable_component", "warning", s.nodes[id].location + "/id",
			fmt.Sprintf("Component %s is unreachable from root or its templates; retain it if needed for a later update", id), ""})
	}
	if hasOverlay {
		ds = append(ds, checkModalSemantics(s, surfaceID, reachableIDs, edges)...)
	}
	return ds
}

func validModalTrigger(s referenceSnapshot, trigger string) bool {
	pending := []string{trigger}
	seen := map[string]bool{}
	for len(pending) > 0 {
		id := pending[len(pending)-1]
		pending = pending[:len(pending)-1]
		node, ok := s.nodes[id]
		if !ok || seen[id] {
			return false
		}
		seen[id] = true
		if _, ok := node.component["action"]; ok {
			return false
		}
		if _, ok := node.component["onLinkClick"]; ok {
			return false
		}
		switch str(node.component["component"]) {
		case "Text", "Icon", "Image":
		case "Row", "Column":
			children := array(node.component["children"])
			if len(children) == 0 {
				return false
			}
			for _, child := range children {
				childID, ok := child.(string)
				if !ok {
					return false
				}
				pending = append(pending, childID)
			}
		default:
			return false
		}
	}
	return true
}

func checkModalSemantics(s referenceSnapshot, surfaceID string, ids []string, edges map[string][]referenceEdge) []Diagnostic {
	var ds []Diagnostic
	// Nesting restrictions are identical for every owner of the same kind.
	// Visit each descendant once per kind, retaining the first owner for diagnostics.
	hoverSeen, modalSeen := map[string]bool{}, map[string]bool{}
	for _, id := range ids {
		node := s.nodes[id]
		if hover := object(node.component["hover"]); hover != nil {
			if content, ok := hover["content"].(string); ok {
				if _, exists := s.nodes[content]; exists {
					seen := hoverSeen
					stack := []string{content}
					for len(stack) > 0 {
						cur := stack[len(stack)-1]
						stack = stack[:len(stack)-1]
						if seen[cur] {
							continue
						}
						curNode, ok := s.nodes[cur]
						if !ok {
							continue
						}
						seen[cur] = true
						if str(curNode.component["component"]) == "Modal" {
							ds = append(ds, Diagnostic{"modal.nested_modal", "error", curNode.location + "/component",
								fmt.Sprintf("Surface %s hover overlay on %s cannot nest Modal %s", surfaceID, id, cur),
								"Move nested modal content inline or open it from the main card instead."})
						}
						if curHover := object(curNode.component["hover"]); curHover != nil {
							if _, ok := curHover["content"].(string); ok {
								ds = append(ds, Diagnostic{"hover.nested_overlay", "error", curNode.location + "/hover/content",
									fmt.Sprintf("Surface %s hover overlay on %s cannot nest hover.content on %s", surfaceID, id, cur),
									"Remove nested hover.content inside an overlay; use inline content or plain hover text instead."})
							}
						}
						for _, edge := range edges[cur] {
							if !seen[edge.target] {
								stack = append(stack, edge.target)
							}
						}
					}
				}
			}
		}
		if str(node.component["component"]) != "Modal" {
			continue
		}
		if hover := object(node.component["hover"]); hover != nil {
			if _, ok := hover["content"].(string); ok {
				ds = append(ds, Diagnostic{"hover.nested_overlay", "error", node.location + "/hover/content",
					fmt.Sprintf("Surface %s Modal %s cannot declare hover.content on itself", surfaceID, id),
					"Attach hover to a component inside Modal.trigger instead of the Modal container."})
			}
		}
		if trigger, ok := node.component["trigger"].(string); ok {
			if _, exists := s.nodes[trigger]; exists && !validModalTrigger(s, trigger) {
				ds = append(ds, Diagnostic{"modal.invalid_trigger", "error", node.location + "/trigger",
					fmt.Sprintf("Surface %s Modal %s trigger %s must be a non-interactive Text, Icon, Image, or Row/Column of those", surfaceID, id, trigger),
					"Remove action/onLinkClick and use only Text, Icon, Image, Row, or Column inside Modal.trigger."})
			}
		}
		if content, ok := node.component["content"].(string); ok {
			if _, exists := s.nodes[content]; exists {
				seen := modalSeen
				stack := []string{content}
				for len(stack) > 0 {
					cur := stack[len(stack)-1]
					stack = stack[:len(stack)-1]
					if seen[cur] {
						continue
					}
					curNode, ok := s.nodes[cur]
					if !ok {
						continue
					}
					seen[cur] = true
					if str(curNode.component["component"]) == "Modal" {
						ds = append(ds, Diagnostic{"modal.nested_modal", "error", curNode.location + "/component",
							fmt.Sprintf("Surface %s Modal %s cannot nest Modal %s inside its content", surfaceID, id, cur),
							"Move nested modal content inline or open it from the main card instead."})
					}
					if curHover := object(curNode.component["hover"]); curHover != nil {
						if _, ok := curHover["content"].(string); ok {
							ds = append(ds, Diagnostic{"hover.nested_overlay", "error", curNode.location + "/hover/content",
								fmt.Sprintf("Surface %s Modal %s cannot nest hover.content on %s inside its content", surfaceID, id, cur),
								"Remove nested hover.content inside Modal.content; use inline content or plain hover text instead."})
						}
					}
					for _, edge := range edges[cur] {
						if !seen[edge.target] {
							stack = append(stack, edge.target)
						}
					}
				}
			}
		}
	}
	return ds
}

// checkStaticOwnership follows source references in renderer DFS order. Template
// source IDs are global: indexed clones do not include the owning container ID.
func checkStaticOwnership(s referenceSnapshot, surfaceID string, edges map[string][]referenceEdge) []Diagnostic {
	ds := []Diagnostic{}
	type owner struct{ id, location string }
	owners := map[string]owner{}
	visited := map[string]bool{"root": true}
	order := []string{"root"}
	templates := []owner{}
	type frame struct {
		id   string
		next int
	}
	stack := []frame{{"root", 0}}
	for len(stack) > 0 {
		top := &stack[len(stack)-1]
		if top.next == len(edges[top.id]) {
			stack = stack[:len(stack)-1]
			continue
		}
		id := top.id
		edge := edges[id][top.next]
		top.next++
		if _, ok := s.nodes[edge.target]; !ok {
			continue
		}
		if edge.template {
			templates = append(templates, owner{edge.target, edge.location})
		}
		if parent, ok := owners[edge.target]; ok {
			code := "reference.multiple_parents"
			if parent.id == id {
				code = "reference.duplicate_child"
			}
			ds = append(ds, Diagnostic{code, "error", edge.location,
				fmt.Sprintf("Surface %s child %s is referenced by %s (%s) and %s (%s)",
					surfaceID, edge.target, parent.id, parent.location, id, edge.location),
				"Keep one reference per component ID; use distinct IDs for separate placements."})
		} else {
			owners[edge.target] = owner{id, edge.location}
		}
		if !visited[edge.target] {
			visited[edge.target] = true
			order = append(order, edge.target)
			stack = append(stack, frame{edge.target, 0})
		}
	}
	staticReachable := func(seeds []owner) map[string]string {
		found := map[string]string{}
		pending := []owner{}
		for i := len(seeds) - 1; i >= 0; i-- {
			pending = append(pending, seeds[i])
		}
		for len(pending) > 0 {
			item := pending[len(pending)-1]
			pending = pending[:len(pending)-1]
			if _, ok := found[item.id]; ok {
				continue
			}
			found[item.id] = item.location
			children := edges[item.id]
			for i := len(children) - 1; i >= 0; i-- {
				edge := children[i]
				_, exists := s.nodes[edge.target]
				_, seen := found[edge.target]
				if !edge.template && exists && !seen {
					pending = append(pending, owner{edge.target, item.location})
				}
			}
		}
		return found
	}
	// Nest expands every snapshot template, including unreachable containers.
	orphans := []string{}
	for id := range s.nodes {
		if !visited[id] {
			orphans = append(orphans, id)
		}
	}
	sort.Strings(orphans)
	for _, id := range orphans {
		for _, edge := range edges[id] {
			if _, exists := s.nodes[edge.target]; edge.template && exists {
				templates = append(templates, owner{edge.target, edge.location})
			}
		}
	}
	static := staticReachable([]owner{{"root", s.nodes["root"].location + "/id"}})
	sources := staticReachable(templates)
	conflicts := []owner{}
	if _, ok := sources["root"]; ok {
		conflicts = append(conflicts, owner{"root", s.nodes["root"].location + "/id"})
	}
	for _, id := range order {
		_, live := static[id]
		_, source := sources[id]
		if !live || source {
			continue
		}
		for _, edge := range edges[id] {
			if _, ok := sources[edge.target]; !edge.template && ok {
				conflicts = append(conflicts, owner{edge.target, edge.location})
			}
		}
	}
	for _, conflict := range conflicts {
		ds = append(ds, Diagnostic{"reference.template_source_referenced", "error", conflict.location,
			fmt.Sprintf("Surface %s statically references template source %s (%s); template reference %s removes this source subtree",
				surfaceID, conflict.id, conflict.location, sources[conflict.id]),
			"Use separate component IDs for static content and every template source subtree."})
	}
	return ds
}

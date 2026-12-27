"""Bounded JS/TS test hints. These paths are never resolved call evidence."""

from __future__ import annotations

from collections import defaultdict

from pmap.langs.javascript import GRAMMAR_BY_EXT, OBJECT_METHOD, SYMBOL_HOOK
from pmap.models import ActualMap
from pmap.twins_harvest import is_test_path


def effect_hints(actual: ActualMap, selected: set[str], edited: set[str], depth: int) -> dict[str, dict]:
    """Relate tests via a shared binding or a call deferred inside an object.

    At depth two consider a declaration and its direct callees. A changed
    writer can affect a reader. For a changed reader, look for tests that
    both configure and inspect the same state, not just every other reader.
    """
    extensions = tuple(GRAMMAR_BY_EXT)
    if depth < 2 or not (selected or any(path.endswith(extensions) for path in edited)):
        return {}
    errors = {e.path for e in actual.errors}
    paths = {n.id: n.location.path for n in actual.nodes if not n.external and n.location
             and n.location.path.endswith(extensions) and n.location.path not in errors}
    selected = selected.intersection(paths)
    if not selected and not edited.intersection(paths.values()):
        return {}
    tests = {p for p in set(paths.values()) if is_test_path(p)}
    access = {n.id: {(paths[n.id], name): mode for name, mode in n.module_state.items()}
              for n in actual.nodes if n.module_state and n.id in paths and paths[n.id] not in tests}
    calls = defaultdict(set)
    deferred = defaultdict(set)
    hooks = defaultdict(dict)
    sites = defaultdict(set)
    readers = defaultdict(lambda: defaultdict(set))
    writers = defaultdict(dict)
    for edge in actual.edges:
        src, dst = edge.from_id, edge.to_id
        if edge.kind != "calls" or edge.type_only or src not in paths or not edge.location:
            continue
        if edge.confidence == "inferred" and edge.source == SYMBOL_HOOK:
            for target in edge.candidates or ():
                if target in selected:
                    hooks[src][target] = edge.target_symbol
            continue
        if dst not in paths or paths[dst] in tests:
            continue
        if edge.confidence == "inferred" and edge.source == OBJECT_METHOD and edge.candidates == [dst]:
            deferred[src].add(dst)
        if edge.confidence != "resolved":
            continue
        calls[src].add(dst)
        test = paths[src]
        if test not in tests:
            continue
        sites[test, edge.location.line].add(dst)
        if test in edited:
            selected.add(src)
        for key, mode in access.get(dst, {}).items():
            # A setter can read its prior value during an update. Require
            # a separate, read-only observation in the suggested test.
            if mode == "read":
                readers[key][test].add(dst)
            if mode != "read":
                writers[key][test] = dst

    hints = {}

    def share(changed, accessor, context=None):
        for (module, binding), mode in access.get(accessor, {}).items():
            key = module, binding
            for path, getters in readers[key].items():
                # Another getter on the same object might access a different
                # field. For a read require the precise accessor in the test.
                if mode == "read" and (path not in writers[key] or accessor not in getters):
                    continue
                reader = accessor if mode == "read" else min(getters)
                evidence = dict(reason="state_hint", changed=changed, module=module, binding=binding,
                                accessor=accessor, access=mode, reader=reader)
                if mode == "read":
                    evidence["writer"] = writers[key][path]
                if context:
                    evidence["context"] = context
                hints.setdefault(path, evidence)

    for changed in sorted(selected):
        share(changed, changed)
        for target in sorted(calls[changed]):
            share(changed, target)

    # A test may call a factory beside the edited function, e.g. check(make()).
    # Require both to reach the very same accessor. Only then consider state
    # accessed by the factory's deferred callback. No recursive propagation.
    for (test, line), targets in sites.items():
        for dispatcher in sorted(targets & hooks.keys()):
            for changed, key in hooks[dispatcher].items():
                hints.setdefault(test, dict(reason="callback_hint", changed=changed,
                                            dispatcher=dispatcher, key=key, line=line))
        for factory in sorted(targets & deferred.keys()):
            for changed in sorted(deferred[factory] & selected):
                hints.setdefault(test, dict(reason="callback_hint", changed=changed, factory=factory, line=line))
            for changed in sorted((targets & selected) - {factory}):
                shared = calls[changed] & access.keys()
                if not shared:
                    continue
                bridge = next(((via, min(calls[via] & shared)) for via in sorted(calls[factory])
                               if calls[via] & shared), None)
                if bridge is None:
                    continue
                via, common = bridge
                for handler in sorted(deferred[factory]):
                    context = dict(test=test, line=line, factory=factory, via=via, common=common, handler=handler)
                    for target in sorted(calls[handler]):
                        share(changed, target, context)
    return hints

# Which tests would the map suggest before a change?

Run this command from the project root with the repository history available. Python 3.9+ and Git are sufficient.

```bash
python3 bench/impact_history.py --rev db39a11bcbaa08e498c31e0ceb101817e2ce3a17
```

The script walks up to 20 first-parent changes. For each change it scans the **parent** commit. Only modified Python files in `pmap/` become inputs. It holds out modified `tests/test_*.py` files and checks whether those paths appear in the suggestions. This excludes new files, deletions and changes with no matching source or test edits. A merge counts once against its first parent.

## Results on this repository

The run included 11 changes and 13 edits of existing test files. Across these changes the parent maps contained 73 test files in total, counting the same file once per change. The script emits the paths and commit IDs behind each count.

| Selection | Suggested files across changes | Co-edited test files found |
| --- | ---: | ---: |
| Direct dependencies | 36 | 12 of 13 |
| Up to two steps | 61 | 13 of 13 |
| Declarations touched on the parent side, two steps | 24 | 9 of 13 |
| First three per change, alphabetical, two steps | 31 | 12 of 13 |
| First three per change, ranked, two steps | 31 | 13 of 13 |

The nearest tests come first. At equal distance a call or inheritance takes priority over an import, then paths break ties. In a working tree, changed tests go ahead of those suggestions. The replay withholds test edits so that rule cannot reveal the answers.

The declaration row uses only the old line ranges in each source patch and the parent map. It cannot see newly added declarations or the new side of an insertion. Unlike file mode, a same-file call consumes a step and an unrelated import of that file is insufficient. The replay found fewer co-edits in this narrower view. Use it to inspect callers of a particular function and keep file mode for broad review. A live `--symbols` comparison also examines the working tree.

This is a small, retrospective comparison on the project used to develop the ranking. A co-edit does not establish a failing test. An unchanged test may be essential. The results describe this history only and do not justify skipping the rest of a test suite.

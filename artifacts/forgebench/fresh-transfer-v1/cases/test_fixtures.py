"""Cross-check handwritten outputs without executing submissions or fixture source.

Run with Python 3.11+ from this directory. The trusted sandbox grader separately
runs the references and faulty starters. This file never imports either one.
"""
import ast
import csv
import itertools
import json
from collections import Counter, defaultdict
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
TASKS = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))
REFERENCE = json.loads((HERE / "reference.json").read_text(encoding="utf-8"))


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)


def quoted(action, line):
    # csv handles quote escapes. Prefix parity independently locates raw field starts.
    if action == "decode":
        return next(csv.reader([line], delimiter="|", strict=True)) if line else [""]
    starts = [0] + [i+1 for i, c in enumerate(line) if c == "|" and line[:i].count('"') % 2 == 0]
    if action == "offsets":
        return starts
    ends = [x-1 for x in starts[1:]] + [len(line)]
    return [i for i, (a, b) in enumerate(zip(starts, ends)) if line[a:b] in {"NA", ""}]


def ragged(action, rows):
    missing = object()
    columns = list(itertools.zip_longest(*rows, fillvalue=missing))
    if action == "transpose":
        return [["NA" if x is missing else x for x in col] for col in columns]
    if action == "profile":
        return [[col.count(missing), col.count(None), sum(x not in (missing, None) for x in col)]
                for col in columns]
    useful = [c for c in columns if any(v not in (missing, None) for v in c)]
    return [[None if col[i] is missing else col[i] for col in useful] for i in range(len(rows))]


def counters(action, events):
    result = []
    for i, (name, current) in enumerate(events):
        earlier = [v for k, v in events[:i] if k.strip().lower() == name.strip().lower()]
        if action == "wrap":
            value = 0 if not earlier else len(range(earlier[-1], 100)) + current
            result.append(value - 100 if value >= 100 else value)
        elif current is None or not earlier or earlier[-1] is None:
            result.append(None)
        else:
            delta = current - earlier[-1]
            result.append(current if action == "reset" and delta < 0 else delta)
    return result


def paths(action, request):
    root, queries = request
    missing = object()
    hits = []
    for path in queries:
        val = root
        for step in path:
            if not isinstance(val, (dict, list)):
                val = missing
                break
            try:
                val = val[step]
            except (KeyError, IndexError, TypeError):
                val = missing
                break
        hits.append(val)
    if action == "presence":
        return ["missing" if x is missing else "null" if x is None else "value" for x in hits]
    if action == "fallback":
        return next((x for x in hits if x is not missing and x is not None), None)
    return list(itertools.chain.from_iterable(x for x in hits if type(x) is list))


def runs(action, request):
    raw, *args = request
    expanded = [key for key, amount in raw for _ in range(amount)]
    if action == "slice":
        expanded = expanded[args[0]:args[1]]
    groups = [(k, len(list(v))) for k, v in itertools.groupby(expanded)]
    if action == "locate":
        index = [[k, i] for k, length in groups for i in range(length)]
        return [index[i] if i in range(len(index)) else None for i in args[0]]
    size = args[0] if action == "pack" else len(expanded) + 1
    return [[key, min(size, length-i)] for key, length in groups for i in range(0, length, size)]


def fold(action, lines):
    heads = [i for i, s in enumerate(lines) if s and s[0] != "+"]
    groups = {i: [i] for i in heads}
    detached = []
    for i, s in enumerate(lines):
        if s.startswith("+"):
            parent = next((j for j in reversed(range(i)) if not lines[j].startswith("+")), None)
            if parent in groups:
                groups[parent].append(i)
            else:
                detached.append([i, s[1:]])
    if action == "detached":
        return detached
    if action == "ranges":
        return [[head, max(indexes)] for head, indexes in groups.items()]
    return [" ".join([lines[h]] + [lines[j][1:] for j in indexes[1:]]) for h, indexes in groups.items()]


def codes(action, request):
    def normalize(values):
        return [(s or "").casefold().strip() or None for s in values]

    if action == "factorize":
        names = normalize(request)
        vocab = dict.fromkeys(filter(None, names))
        lookup = {k: i for i, k in enumerate(vocab)}
        return [list(vocab), [lookup.get(k, -1) for k in names]]
    columns, values = request
    labels = normalize(columns)
    if action == "decode":
        index = dict(enumerate(labels))
        return [index.get(i) for i in values]
    matches = defaultdict(list)
    for i, x in enumerate(labels):
        if x:
            matches[x].append(i)
    return [[int(i in matches[v]) for i in range(len(labels))] for v in normalize(values)]


def raster(action, request):
    height, width, points = request
    samples = defaultdict(list)
    for i, j, v in points:
        if i in range(height) and j in range(width):
            samples[i, j].append(v)
    if action == "latest":
        return [[samples.get((i, j), [None])[-1] for j in range(width)] for i in range(height)]
    if action == "collapse":
        return [[i, j, sum(v)] for (i, j), v in sorted(samples.items()) if sum(v)]
    return [[i, j, sum((i+di, j+dj) in samples for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
            for i, j in samples]


CHECKS = dict(quoted=quoted, ragged=ragged, counters=counters, paths=paths, runs=runs,
              fold=fold, codes=codes, raster=raster)


class Cases(unittest.TestCase):
    def test_shape_and_boundaries(self):
        self.assertEqual(len(TASKS), 24)
        self.assertEqual(len(REFERENCE), 24)
        self.assertEqual(len(set(REFERENCE.values())), 24)
        self.assertEqual(Counter(task["family"] for task in TASKS), {name: 3 for name in CHECKS})
        self.assertEqual(set(REFERENCE), {t["id"] for t in TASKS})
        for task in TASKS:
            with self.subTest(task=task["id"]):
                files = task["files"]
                self.assertEqual(set(files), {"helpers.py", "service.py"})
                self.assertLessEqual(sum(len(s.split()) for s in [task["prompt"], *files.values()]), 250)
                self.assertNotEqual(files["service.py"], REFERENCE[task["id"]])
                for source in (files["helpers.py"], files["service.py"], REFERENCE[task["id"]]):
                    body = ast.parse(source).body
                    self.assertEqual(len(body), 1)
                    self.assertIsInstance(body[0], ast.FunctionDef)
                    self.assertFalse(any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(body[0])))
                    if source != files["helpers.py"]:
                        self.assertEqual(body[0].name, "solve")
                        self.assertEqual([a.arg for a in body[0].args.args], ["data"])
                self.assertEqual(len(task["visible"]), 2)
                self.assertEqual(len(task["hidden"]), 6)
                inputs = [canonical(e["input"]) for e in task["visible"] + task["hidden"]]
                self.assertEqual(len(set(inputs)), len(inputs))

    def test_all_answers_with_independent_oracles(self):
        for task in TASKS:
            family, action = task["id"].split("-")
            self.assertEqual(family, task["family"])
            for group in ["visible", "hidden"]:
                for i, item in enumerate(task[group]):
                    with self.subTest(task=task["id"], group=group, index=i):
                        self.assertEqual(set(item), {"input", "expected"})
                        self.assertEqual(canonical(CHECKS[family](action, item["input"])),
                                         canonical(item["expected"]))


if __name__ == "__main__":
    unittest.main()

"""Authoring source. Both sets of answers were calculated by hand from each contract.
Never derive expected results by running either implementation.
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
TASKS = []
REFERENCE = {}


def case(family, name, prompt, helper, solution, original, fault, visible, hidden):
    """Make one intentional fault in a verified span. Keep the helper read-only."""
    key = family + "-" + name
    assert key not in REFERENCE
    service = "def solve(data):\n" + solution.strip("\n") + "\n"
    assert service.count(original) == 1, key
    REFERENCE[key] = service

    def examples(rows):
        return [{"input": a, "expected": b} for a, b in rows]

    TASKS.append(dict(
        id=key, family=family, prompt=prompt,
        files={"service.py": service.replace(original, fault), "helpers.py": helper.strip("\n") + "\n"},
        visible=examples(visible), hidden=examples(hidden),
    ))


# Quoted records. The grammar deliberately omits newlines and malformed quoting.
QUOTED = '''
def fields(line):
    parts = []
    value = ""
    inside = False
    for char in line:
        if char == '"':
            inside = not inside
            value += char
        elif char == "|" and not inside:
            parts.append(value)
            value = ""
        else:
            value += char
    return parts + [value]
'''
GRAMMAR = ('Input is one pipe-delimited line. Each field is unquoted without quotes or pipes, '
           'or entirely double-quoted with literal quotes doubled. Quoted pipes are data. '
           'Empty fields count, including the single empty field of a blank line. ')

case("quoted", "decode", GRAMMAR +
     "Return decoded field strings in order. Remove wrapping quotes and collapse doubled quotes inside. Preserve spaces.",
     QUOTED, '''
    result = []
    for token in fields(data):
        if token.startswith('"'):
            token = token[1:-1].replace('""', '"')
        result.append(token)
    return result
''', """token[1:-1].replace('""', '"')""", "token[1:-1]",
     [('a|"b|c"|"say ""ok"""', ['a', 'b|c', 'say "ok"']), ('| a |', ['', ' a ', ''])],
     [('', ['']), ('""', ['']), ('""""', ['"']), ('"a""b"|""|z', ['a"b','','z']),
      ('||" x "|', ['','',' x ','']), ('"||""x"""', ['||"x"'])])

case("quoted", "missing", GRAMMAR +
     'Return zero-based indexes of missing fields. Only an unquoted empty string or unquoted NA counts. Comparison is exact.',
     QUOTED, '''
    result = []
    for i, token in enumerate(fields(data)):
        if token in ("", "NA"):
            result.append(i)
    return result
''', 'token in ("", "NA")', """token.strip('"') in ("", "NA")""",
     [('"NA"||NA|""', [1,2]), ('a|NA| ', [1])],
     [('', [0]), ('||', [0,1,2]), ('"NA"', []), (' NA |na|NA', [2]),
      ('"a|b"|""|x|', [3]), ('"NA""NA"||NA', [1,2])])

case("quoted", "offsets", GRAMMAR +
     "Return each raw field's zero-based starting character index in order. Count wrapping and doubled quotes.",
     QUOTED, '''
    starts = []
    pos = 0
    for token in fields(data):
        starts.append(pos)
        pos += len(token) + 1
    return starts
''', 'len(token)', """len(token.strip('"'))""",
     [('"a|b"|c', [0,6]), ('a||b', [0,2,3])],
     [('', [0]), ('|', [0,1]), ('""|""|', [0,3,6]), ('"a""b"|x|y', [0,7,9]),
      ('λ|"π"|β', [0,2,6]), ('""""|||', [0,5,6,7])])


# Ragged tables distinguish a missing position from an explicit null.
RAGGED = '''
def width(rows):
    largest = 0
    for row in rows:
        largest = max(largest, len(row))
    return largest
'''

case("ragged", "transpose",
     "Input is a list of rows of integers or nulls, possibly unequal in length. Return columns in index order up to the widest row. Preserve row order. Use the string NA only for absent positions.",
     RAGGED, '''
    result = []
    for j in range(width(data)):
        result.append([row[j] if j < len(row) else "NA" for row in data])
    return result
''', 'j < len(row)', 'j < len(row) and row[j]',
     [([[0,1],[None]], [[0,None],[1,"NA"]]), ([[],[3]], [["NA",3]])],
     [([], []), ([[],[]], []), ([[None]], [[None]]), ([[1],[],[2,0]], [[1,"NA",2],["NA","NA",0]]),
      ([[0],[0],[0]], [[0,0,0]]), ([[2,None],[-1]], [[2,-1],[None,"NA"]])])

case("ragged", "profile",
     "For each column of a ragged list of integer or null rows, return [absent positions, explicit nulls, non-null values]. Include all column indexes below the widest row's length, in order.",
     RAGGED, '''
    result = []
    for j in range(width(data)):
        present = [r[j] for r in data if len(r) > j]
        nulls = present.count(None)
        result.append([len(data) - len(present), nulls, len(present) - nulls])
    return result
''', 'len(present) - nulls', 'len(data) - nulls',
     [([[3],[],[0,None]], [[1,0,2],[2,1,0]]), ([[None],[4]], [[0,1,1]])],
     [([], []), ([[None,None]], [[0,1,0],[0,1,0]]), ([[],[],[1]], [[2,0,1]]),
      ([[3,4],[5]], [[0,0,2],[1,0,1]]), ([[None],[],[None]], [[1,2,0]]),
      ([[3,0],[-2,3]], [[0,0,2],[0,0,2]])])

case("ragged", "compact",
     "Input is a ragged table of integer or null rows. Drop columns containing no non-null value anywhere. Return all rows in order, padding absent retained cells with null. Preserve column order.",
     RAGGED, '''
    keep = []
    for j in range(width(data)):
        if any(j < len(r) and r[j] is not None for r in data):
            keep.append(j)
    return [[r[j] if j < len(r) else None for j in keep] for r in data]
''', 'r[j] is not None', 'r[j]',
     [([[None,0],[None]], [[0],[None]]), ([[1,None,2],[]], [[1,2],[None,None]])],
     [([], []), ([[],[]], [[],[]]), ([[None],[None]], [[],[]]), ([[],[None,0,0]], [[None,None],[0,0]]),
      ([[0,None],[None,1]], [[0,None],[None,1]]), ([[1,2,3],[4]], [[1,2,3],[4,None,None]])])


# Interleaved instrument streams.
SENSORS = '''
def stream(row):
    return row[0].strip().lower()
'''
EVENTS = ("Input is an ordered list of [instrument name, reading]. Names are ASCII strings, "
          "grouped after stripping surrounding whitespace and lowercasing. Work per instrument, "
          "returning one output per input in original order. ")

case("counters", "reset", EVENTS +
     "Readings are nonnegative integers. Return null for a first reading, the increase thereafter, or the new reading itself on a decrease.",
     SENSORS, '''
    last = {}
    result = []
    for row in data:
        k, n = stream(row), row[1]
        if k not in last:
            result.append(None)
        else:
            result.append(n - last[k] if n >= last[k] else n)
        last[k] = n
    return result
''', 'if n >= last[k] else n', 'if n >= last[k] else 0',
     [([["a",9],["a",3],["a",6]], [None,3,3]), ([[" X ",1],["x",1]], [None,0])],
     [([],[]), ([["t",0]], [None]), ([["a",8],["b",1],[" A",2],["b",7]], [None,None,2,6]),
      ([["",6],[" ",0],["",4]], [None,0,4]), ([["k",3],["k",2],["k",1]], [None,2,1]),
      ([["Y",0],[" y ",2],["z",1]], [None,2,None])])

case("counters", "wrap", EVENTS +
     "Each integer reading is from 0 to 99. Return forward distance on a circular counter of size 100. First readings and repeats have distance zero. Assume no full revolutions.",
     SENSORS, '''
    last = {}
    result = []
    for row in data:
        k, n = stream(row), row[1]
        result.append((n - last.get(k, n)) % 100)
        last[k] = n
    return result
''', '% 100', '% 99',
     [([["x",99],["x",0]], [0,1]), ([["k",3],["K",9]], [0,6])],
     [([],[]), ([["a",0],["a",99]], [0,99]), ([["x",7],["x",7]], [0,0]),
      ([["a",80],["b",34],[" A ",5],["B",1]], [0,0,25,67]),
      ([[" ",1],["",0]], [0,99]), ([["X",40],["x",30],["x",20]], [0,90,90])])

case("counters", "restart", EVENTS +
     "Readings are integers or null. Null clears only this instrument's baseline. Return null on missing or first readings after startup or clearing, otherwise the signed change since its previous reading.",
     SENSORS, '''
    last = {}
    result = []
    for row in data:
        k, n = stream(row), row[1]
        prev = last.get(k)
        result.append(None if n is None or prev is None else n - prev)
        last[k] = n
    return result
''', 'last[k] = n', 'if n is not None:\n            last[k] = n',
     [([["x",5],["x",None],["x",7]], [None,None,None]), ([["p",2],["P",-4]], [None,-6])],
     [([],[]), ([["a",None],["a",0],["a",1]], [None,None,1]),
      ([["A",4],["b",8],["a",None],["b",4],["A",4]], [None,None,None,-4,None]),
      ([["a",8],[" a",None],["a",None],["A",1]], [None,None,None,None]),
      ([["a",-2],["a",-3]], [None,-1]), ([["",0],["",None],["",1]], [None,None,None])])

# Nested document extraction. Integer steps can traverse arrays only.
PATH = '''
def lookup(root, path):
    value = root
    for key in path:
        if isinstance(value, dict) and isinstance(key, str) and key in value:
            value = value[key]
        elif isinstance(value, list) and isinstance(key, int) and 0 <= key < len(value):
            value = value[key]
        else:
            return False, None
    return True, value
'''
PATHS = ("Input is [document, paths]. A document contains objects, arrays, integers, strings and null. "
         "Each path is a list of string object keys or nonnegative integer array indexes. "
         "Type mismatch or absent steps mean missing. An empty path reaches the root. ")

case("paths", "presence", PATHS +
     "Return one string per path in order. Use missing for a failed lookup, null for a present null and value otherwise.",
     PATH, '''
    root, paths = data
    result = []
    for path in paths:
        found, value = lookup(root, path)
        if not found:
            result.append("missing")
        elif value is None:
            result.append("null")
        else:
            result.append("value")
    return result
''', 'if not found:', 'if not value:',
     [([{"a":None}, [["a"],["b"]]], ["null","missing"]), ([["z"],[[0],[1]]], ["value","missing"])],
     [([None,[[],[0]]], ["null","missing"]), ([{},[[]]], ["value"]), ([1,[]], []),
      ([{"0":[0]}, [["0",0],[0],["0","0"]]], ["value","missing","missing"]),
      ([["",None],[[1],[0],[0,0]]], ["null","value","missing"]), ([[],[[],[]]], ["value","value"])])

case("paths", "fallback", PATHS +
     "Return the first non-null value reached in path order, including empty containers, zeros and empty strings. Return null if none qualify.",
     PATH, '''
    root, paths = data
    for path in paths:
        found, value = lookup(root, path)
        if found and value is not None:
            return value
    return None
''', 'for path in paths:', 'for path in reversed(paths):',
     [([{"a":0,"b":"next"},[["a"],["b"]]],0), ([[None,2],[[0],[1]]],2)],
     [([{},[]],None), ([["","x"],[[0],[1]]],""),
      ([{"a":[]},[["b"],["a"],[]]],[]), ([None,[[],["x"]]],None),
      ([{"0":["A","B"]},[[0],["0",1],["0",0]]],"B"), ([[1],[[],[0]]],[1])])

case("paths", "arrays", PATHS +
     "Select only paths reaching arrays. Concatenate their contents in path order, expanding exactly one level. Keep repeated paths and all elements, including nulls.",
     PATH, '''
    root, paths = data
    result = []
    for path in paths:
        found, value = lookup(root, path)
        if found and isinstance(value, list):
            result.extend(value)
    return result
''', 'result.extend(value)', 'result.append(value)',
     [([{"v":[1,2]},[["v"],["v"]]], [1,2,1,2]), ([1,[[]]],[])],
     [([[],[[]]],[]), ([["abc",None],[[0],[1]]],[]),
      ([{"x":[[2],None]},[["x"]]],[[2],None]), ([[1,2],[[],[]]], [1,2,1,2]),
      ([{"0":["v"]},[[0],["0"]]],["v"]), ([[[2],[3]],[[1],[0],[9]]],[3,2])])


# Compact repeated records without importing a compression package.
RUNS = '''
def blocks(runs):
    merged = []
    for symbol, count in runs:
        if count == 0:
            continue
        if merged and merged[-1][0] == symbol:
            merged[-1][1] += count
        else:
            merged.append([symbol, count])
    return merged
'''
RUN_INPUT = ("Runs are [string, nonnegative integer count] pairs. Ignore zero counts. "
             "Consecutive equal symbols form one block after zero removal. ")

case("runs", "pack", RUN_INPUT +
     "Input is [runs, positive integer limit]. Return pairs in order, splitting each block into as many full limit-sized pairs as possible followed by a nonzero remainder if any.",
     RUNS, '''
    runs, limit = data
    result = []
    for symbol, count in blocks(runs):
        whole, tail = divmod(count, limit)
        for i in range(whole):
            result.append([symbol, limit])
        if tail:
            result.append([symbol, tail])
    return result
''', 'blocks(runs)', 'runs',
     [([[["x",1],["x",1]],2], [["x",2]]), ([[["z",4]],2], [["z",2],["z",2]])],
     [([[],5],[]), ([[["a",2],["b",0],["a",4]],4],[["a",4],["a",2]]),
      ([[["",0],["",2]],1],[["",1],["",1]]), ([[["x",1],["y",1],["x",1]],2],[["x",1],["y",1],["x",1]]),
      ([[["K",1],["K",3],["K",1]],3],[["K",3],["K",2]]), ([[["a",0]],3],[])])

case("runs", "locate", RUN_INPUT +
     "Input is [runs, positions]. For each integer position, return [symbol, offset within merged block] using zero-based expanded positions and offsets. Return null for negatives and past-end positions. Keep query order.",
     RUNS, '''
    runs, positions = data
    result = []
    for pos in positions:
        hit = None
        for symbol, count in blocks(runs):
            if 0 <= pos < count:
                hit = [symbol, pos]
                break
            pos -= count
        result.append(hit)
    return result
''', '0 <= pos < count', 'pos <= count',
     [([[["a",2],["b",1]], [2,0,3]], [["b",0],["a",0],None]), ([[],[0]], [None])],
     [([[["",1]],[-1,1]], [None,None]), ([[["x",1],["x",3]],[2,3]], [["x",2],["x",3]]),
      ([[["x",0]],[0]], [None]), ([[["y",2]],[1,1,0]], [["y",1],["y",1],["y",0]]),
      ([[["a",1],["z",0],["a",2],["b",4]], [3,7,4]], [["b",0],None,["b",1]]), ([[],[]],[])])

case("runs", "slice", RUN_INPUT +
     "Input is [runs, start, stop] with nonnegative indexes. Return merged pairs encoding only expanded positions start inclusive to stop exclusive. Clip at data end, omit zero counts and return [] for reversed bounds.",
     RUNS, '''
    runs, start, stop = data
    offset = 0
    result = []
    for symbol, count in blocks(runs):
        end = offset + count
        kept = min(stop, end) - max(start, offset)
        if kept > 0:
            result.append([symbol, kept])
        offset = end
    return result
''', 'min(stop, end) - max(start, offset)', 'min(stop, end) - start',
     [([[["a",2],["b",3]],1,4], [["a",1],["b",2]]), ([[["x",3]],2,2],[])],
     [([[],0,3],[]), ([[["x",2]],4,5],[]), ([[["q",2],["q",4]],3,9],[["q",3]]),
      ([[["a",4],["b",1],["a",3]],0,10],[["a",4],["b",1],["a",3]]),
      ([[["a",1],["b",1]],2,0],[]), ([[["a",1],["b",1],["c",1]],1,2],[["b",1]])])


# Folded line readers share one line classifier.
LINES = '''
def classify(line):
    if line == "":
        return "break", ""
    if line.startswith("+"):
        return "part", line[1:]
    return "head", line
'''
FOLD = ("Input is a list of lines. A nonempty line without leading + starts a record. "
        "A leading + adds the remainder, possibly empty, to the current record. "
        "A blank line closes it. Ignore detached additions unless specified. ")

case("fold", "rebuild", FOLD +
     "Return complete record strings in order. Join the head and all its additions with one space between each piece. Preserve original spaces.",
     LINES, '''
    records = []
    active = False
    for line in data:
        kind, value = classify(line)
        if kind == "head":
            active = True
            records.append(value)
        elif kind == "break":
            active = False
        elif active:
            records[-1] += " " + value
    return records
''', 'elif active:', 'elif records:',
     [(["a","","+b"],["a"]), (["+a","b","+c","d"],["b c","d"])],
     [([],[]), (["x","+","++"],["x  +"]), ([" ","+ y"],["   y"]),
      (["x","","","+y","z","+w"],["x","z w"]), (["+",""],[]), (["a","+b","","+c","a"],["a b","a"])])

case("fold", "ranges", FOLD +
     "Return [first, last] inclusive zero-based source line indexes per record, in source order. A closing blank is outside the record.",
     LINES, '''
    result = []
    start = None
    for i, line in enumerate(data):
        kind, value = classify(line)
        if kind != "part":
            if start is not None:
                result.append([start, i - 1])
            start = i if kind == "head" else None
    if start is not None:
        result.append([start, len(data) - 1])
    return result
''', 'start, i - 1', 'start, i',
     [(["a","+b","c"],[[0,1],[2,2]]), (["+a",""],[])],
     [([],[]), (["x"],[[0,0]]), (["","x",""],[[1,1]]),
      (["a","b","c",""],[[0,0],[1,1],[2,2]]), (["+","x","+","+"],[[1,3]]),
      (["x","","+","y","+z",""],[[0,0],[3,4]])])

case("fold", "detached", FOLD +
     "Report detached additions as [zero-based source index, remainder after first +]. A detached addition never starts a record. Keep source order.",
     LINES, '''
    detached = []
    active = False
    for i, line in enumerate(data):
        kind, text = classify(line)
        if kind == "head":
            active = True
        elif kind == "break":
            active = False
        elif not active:
            detached.append([i, text])
    return detached
''', 'detached.append([i, text])', 'detached.append([i, text])\n            active = True',
     [(["+x","+y"],[[0,"x"],[1,"y"]]), (["a","+b","","+c"],[[3,"c"]])],
     [([],[]), (["+","++"],[[0,""],[1,"+"]]), ([" ","+x"],[]),
      (["","","+a","+b","z","+"],[[2,"a"],[3,"b"]]), (["a","b","+x"],[]),
      (["+1","h","","+2","+3"],[[0,"1"],[3,"2"],[4,"3"]])])

# Categorical features for an environmental survey.
CATEGORIES = '''
def category(value):
    if value is None:
        return None
    text = value.strip().lower()
    return text if text else None
'''
CODES = ("Each category is an ASCII string or null. Strip surrounding whitespace and lowercase. "
         "Null and normalized empty strings are missing. ")

case("codes", "factorize", CODES +
     "Input is a list of categories. Return [vocabulary, codes]. Vocabulary contains distinct nonmissing normalized names in first occurrence order. Use zero-based vocabulary indexes and -1 for missing values.",
     CATEGORIES, '''
    names = []
    codes = []
    for value in data:
        key = category(value)
        if key is None:
            codes.append(-1)
        else:
            if key not in names:
                names.append(key)
            codes.append(names.index(key))
    return [names, codes]
''', 'if key not in names:', 'if not names or key != names[-1]:',
     [(["B","a"," b "],[["b","a"],[0,1,0]]), ([" ",None,"X"],[["x"],[-1,-1,0]])],
     [([],[[],[]]), ([""," \t"],[[],[-1,-1]]), (["W","w",None],[["w"],[0,0,-1]]),
      (["b","b 2","B","B 2"],[["b","b 2"],[0,1,0,1]]),
      (["1"," 2 ",None,"1"],[["1","2"],[0,1,-1,0]]), (["y"," x ","z","X"],[["y","x","z"],[0,1,2,1]])])

case("codes", "onehot", CODES +
     "Input is [column names, values]. Return one integer row per value with one position per supplied column, preserving order. Use 1 for each nonmissing match and 0 elsewhere. Duplicated columns match independently.",
     CATEGORIES, '''
    columns, values = data
    names = [category(c) for c in columns]
    rows = []
    for value in values:
        key = category(value)
        rows.append([int(key is not None and c == key) for c in names])
    return rows
''', 'key is not None and c == key', 'c == key',
     [([["A",None],["a",""]],[[1,0],[0,0]]), ([["x","X"],["x"]],[[1,1]])],
     [([[],["a",None]],[[],[]]), ([[None],[]],[]), ([[None," "],[None,"z"]],[[0,0],[0,0]]),
      ([["A"," b ","a"],[" b","a","c"]],[[0,1,0],[1,0,1],[0,0,0]]),
      ([[" ","x"],[" "," X"]],[[0,0],[0,1]]), ([["v"],["x","v"]],[[0],[1]])])

case("codes", "decode", CODES +
     "Input is [category list, integer codes]. Codes are zero-based positions in the original list before normalization. Return normalized names in code order. Use null for missing names and all invalid positions, including negatives.",
     CATEGORIES, '''
    names, codes = data
    result = []
    for i in codes:
        if 0 <= i < len(names):
            result.append(category(names[i]))
        else:
            result.append(None)
    return result
''', '0 <= i < len(names)', '-len(names) <= i < len(names)',
     [([["A"," B "],[-1,1,0]],[None,"b","a"]), ([[None],[0,1]], [None,None])],
     [([[],[-2,0]], [None,None]), ([["z"],[]],[]), ([["A"],[-1,-2,0]], [None,None,"a"]),
      ([["x",None," y"],[2,1,2]], ["y",None,"y"]), ([[" ", "x"],[0,-1]], [None,None]),
      ([["a","B"],[-2,2,0]], [None,None,"a"])])


# Sparse array observations. Coordinates are row first, then column.
GRID = '''
def cells(data):
    rows, columns, samples = data
    return [[r, c, n] for r, c, n in samples
            if 0 <= r < rows and 0 <= c < columns]
'''
RASTER = ("Input is [row count, column count, samples] with nonnegative dimensions. "
          "Each sample holds integer [row, column, reading]. Coordinates are zero-based. "
          "Ignore out-of-bounds samples. ")

case("raster", "latest", RASTER +
     "Return a dense list of rows in increasing index order, with columns increasing left to right. Use the last reading at each cell, or null when absent.",
     GRID, '''
    rows, columns, samples = data
    out = [[None] * columns for i in range(rows)]
    for r, c, n in cells(data):
        out[r][c] = n
    return out
''', '[[None] * columns for i in range(rows)]', '[[None] * columns] * rows',
     [([2,2,[[1,0,4]]], [[None,None],[4,None]]), ([1,1,[[0,0,1],[0,0,2]]], [[2]])],
     [([0,5,[]],[]), ([2,0,[[0,0,1]]],[[],[]]), ([1,3,[[-1,2,5],[0,3,4]]],[[None,None,None]]),
      ([2,1,[[0,0,7],[1,0,0]]],[[7],[0]]), ([2,3,[[1,2,-1],[0,0,1]]],[[1,None,None],[None,None,-1]]),
      ([3,1,[[2,0,8],[2,0,-3]]],[[None],[None],[-3]])])

case("raster", "collapse", RASTER +
     "Sum readings per cell. Return only nonzero cells as [row, column, total] triples sorted by increasing row then increasing column. Keep negative totals.",
     GRID, '''
    totals = {}
    for r, c, n in cells(data):
        key = (r, c)
        totals[key] = totals.get(key, 0) + n
    return [[r, c, totals[r, c]] for r, c in sorted(totals) if totals[r, c] != 0]
''', 'sorted(totals) if totals[r, c] != 0', 'totals if totals[r, c] > 0',
     [([2,2,[[1,0,2],[0,1,-3]]],[[0,1,-3],[1,0,2]]), ([1,1,[[0,0,2],[0,0,-2]]],[])],
     [([1,0,[[0,0,3]]],[]), ([2,3,[]],[]), ([1,3,[[0,2,4],[0,0,1]]],[[0,0,1],[0,2,4]]),
      ([2,1,[[1,0,-1],[1,0,-2],[-1,0,6]]],[[1,0,-3]]),
      ([1,1,[[0,0,0]]],[]), ([2,2,[[1,1,3],[0,1,7],[1,1,-4],[0,0,2]]],[[0,0,2],[0,1,7],[1,1,-1]])])

case("raster", "neighbors", RASTER +
     "For each distinct sampled cell count the distinct other sampled cells one step away horizontally or vertically. Zero readings still mark cells. Return [row, column, count] triples in first valid appearance order.",
     GRID, '''
    points = []
    for r, c, value in cells(data):
        if (r, c) not in points:
            points.append((r, c))
    out = []
    for r, c in points:
        count = sum(1 for a, b in points if abs(r-a) + abs(c-b) == 1)
        out.append([r, c, count])
    return out
''', 'abs(r-a) + abs(c-b) == 1', 'max(abs(r-a), abs(c-b)) == 1',
     [([2,2,[[0,0,1],[1,1,0]]],[[0,0,0],[1,1,0]]), ([1,2,[[0,1,7],[0,0,1]]],[[0,1,1],[0,0,1]])],
     [([0,0,[]],[]), ([1,1,[[0,0,3],[0,0,4]]],[[0,0,0]]),
      ([2,2,[[1,0,1],[0,1,1],[0,0,1]]],[[1,0,1],[0,1,1],[0,0,2]]),
      ([1,3,[[0,2,1],[0,0,1],[0,1,0]]],[[0,2,1],[0,0,1],[0,1,2]]),
      ([2,3,[[-1,0,3],[0,0,0],[1,1,2],[0,0,4]]],[[0,0,0],[1,1,0]]),
      ([3,1,[[0,0,0],[2,0,2]]],[[0,0,0],[2,0,0]])])


def serialize(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


if __name__ == "__main__":
    for filename, values in [("tasks.json", TASKS), ("reference.json", REFERENCE)]:
        (BASE / filename).write_text(serialize(values), encoding="utf-8")

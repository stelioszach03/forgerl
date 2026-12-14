"""Rebuild eight small public QuixBugs adaptations without importing their source.

Pass the pinned GitHub source ZIP on stdin. This only reads named text members.
The small, exhaustive answer computations are independent of the starter/fix.
"""
import argparse
import ast
import hashlib
import io
import itertools
import json
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
COMMIT = "4257f44b0ff1181dedaedee6a447e133219fcebf"
ZIP_SHA = "0926648bc8bb4a027428785c5fbb8e36acae4555e4beec181934859d53298c62"
SOURCE = "https://github.com/jkoppel/QuixBugs/blob/" + COMMIT + "/"


# These trusted oracles use brute-force enumeration on very short inputs.
def max_span(values):
    return max(sum(values[i:j]) for i in range(len(values)+1) for j in range(i, len(values)+1))


def balanced(text):
    while "()" in text:
        text = text.replace("()", "")
    return text == ""


def increasing(values):
    for length in range(len(values), -1, -1):
        for seq in itertools.combinations(values, length):
            if list(seq) == sorted(set(seq)):
                return length


def substring(pair):
    left, right = pair
    return max(j-i for i in range(len(left)+1) for j in range(i, len(left)+1) if left[i:j] in right)


def successor(values):
    return min((list(v) for v in itertools.permutations(values) if list(v) > values), default=None)


def palindrome(digits):
    candidate = int("".join(map(str, digits))) + 1
    while str(candidate) != str(candidate)[::-1]:
        candidate += 1
    return list(map(int, str(candidate)))


def numeral(pair):
    value, radix = pair
    power = 1
    while power * radix <= value:
        power *= radix
    digits = []
    while power:
        digit = 0
        while value >= power:
            value -= power
            digit += 1
        digits.append(chr(48+digit if digit < 10 else 55+digit))
        power //= radix
    return "".join(digits)


def build(archive):
    records, refs, sources = [], {}, {}
    prefix = f"QuixBugs-{COMMIT}/"

    def text(path):
        member = archive.getinfo(prefix + path)
        if not 0 < member.file_size < 32768:
            raise ValueError("Unexpected member size")
        body = archive.read(member)
        sources[path] = {"url": SOURCE + path, "sha256": hashlib.sha256(body).hexdigest()}
        return body.decode("utf-8")

    license_text = text("LICENSE")

    def add(name, prompt, helper, first_line, checks, expected, changes=()):
        key = "quix-" + name.replace("_", "-")

        def adapt(directory):
            raw = text(f"{directory}/{name}.py")
            before_docs = raw.split('"""', 1)[0].strip()
            _, body = before_docs.split("def "+name+"(", 1)
            body = body.split("\n", 1)[1]
            for old, new in changes:
                if body.count(old) != 1:
                    raise ValueError(f"Unexpected source in {name}")
                body = body.replace(old, new)
            return "def solve(data):\n" + ("    " + first_line + "\n" if first_line else "") + body + "\n"

        starter, fixed = (adapt(d) for d in ["python_programs", "correct_python_programs"])
        a, b = starter.splitlines(), fixed.splitlines()
        if len(a) != len(b) or sum(x != y for x, y in zip(a, b)) != 1:
            raise ValueError(f"Expected one differing line for {name}")
        for program in [starter, fixed, helper]:
            module = ast.parse(program)
            if len(module.body) != 1 or not isinstance(module.body[0], ast.FunctionDef):
                raise ValueError(f"Unexpected shape for {name}")
            if any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(module)):
                raise ValueError(f"Unexpected import for {name}")
        if len(checks) != 8 or len(set(map(json.dumps, checks))) != 8:
            raise ValueError(f"Need 8 separate examples for {name}")
        rows = [{"input": data, "expected": expected(data)} for data in checks]
        records.append(dict(id=key, family="quixbugs", prompt=prompt,
                            files={"service.py": starter, "helpers.py": helper + "\n"},
                            visible=rows[:2], hidden=rows[2:]))
        refs[key] = fixed

    add("max_sublist_sum",
        "Input is a list of integers. Return the largest sum of a contiguous slice. An empty slice with sum zero is allowed, including when all entries are negative.",
        "def better(best, current):\n    return max(best, current)",
        "arr = data",
        [[-4, 3, 5], [1, 2], [], [-3, -2], [5, -20, 7], [-1, 4, -1, 4], [0, -1, 0], [3, -1, 4, -2, 1]],
        max_span, [("max(max_so_far, max_ending_here)", "better(max_so_far, max_ending_here)")])

    add("is_valid_parenthesization",
        "Given a string containing only opening and closing parentheses, return a boolean. The string is valid exactly when no prefix closes more pairs than it opens and all pairs are closed at the end. The empty string is valid.",
        'def opens(char):\n    return char == "("',
        "parens = data",
        ["(()", "()", "", ")(", "(", "((()))()", "()())", "(())(()"], balanced,
        [("paren == '('", "opens(paren)")])

    add("bucketsort",
        "Input is [values, k] with integer k from 1 to 20 and a list of integers from 0 through k-1. Return all values in nondecreasing order, preserving multiplicity. Empty input values yield an empty list.",
        "def histogram(arr, k):\n    counts = [0] * k\n    for x in arr:\n        counts[x] += 1\n    return counts",
        "arr, k = data",
        [[[2, 0, 2], 3], [[], 4], [[0], 1], [[3, 3, 1, 2], 5], [[0, 0], 2],
         [[2, 1, 0], 3], [[1], 4], [[4, 0, 3, 2, 4], 5]],
        lambda pair: sorted(pair[0]),
        [("    counts = [0] * k\n    for x in arr:\n        counts[x] += 1", "    counts = histogram(arr, k)")])

    add("lis",
        "Given a list of integers, return the length of its longest strictly increasing subsequence. Elements retain input order but need not be adjacent. Equal values cannot extend a subsequence. Return zero for an empty list.",
        "def usable_ends(arr, ends, longest, val):\n    return [j for j in range(1, longest + 1) if arr[ends[j]] < val]",
        "arr = data",
        [[2, 4, 6, 1], [1, 1, 1], [], [1, 3, 5, 2], [-5, -3, -1, -6, -4],
         [8, 6, 4], [2, 2, 3, 1], [5, 1, 2, 4, 3, 6]], increasing,
        [("[j for j in range(1, longest + 1) if arr[ends[j]] < val]", "usable_ends(arr, ends, longest, val)")])

    add("lcs_length",
        "Input is [left, right], two strings. Return the length of their longest shared contiguous substring, matching case exactly. Return zero when there is no common character or either string is empty.",
        "def length_at(dp, i, j):\n    return dp.get((i, j), 0)",
        "s, t = data",
        [["ab", "ab"], ["abc", "xyz"], ["", "abc"], ["aaa", "a"], ["abXcd", "abcd"],
         ["Moon", "moon"], ["xABAy", "ZABA"], ["miss", "island"]], substring,
        [("    from collections import Counter\n\n    dp = Counter()", "    dp = {}"),
         ("dp[i - 1, j", "length_at(dp, i - 1, j"), ("] + 1", ") + 1")])

    add("next_permutation",
        "Input is a list of distinct integers. Return its immediate lexicographic successor among all permutations of those integers, or null if none is greater, including empty and singleton inputs.",
        "def swap_tail(perm, i, j):\n    out = list(perm)\n    out[i], out[j] = perm[j], perm[i]\n    out[i+1:] = reversed(out[i+1:])\n    return out",
        "perm = data",
        [[1, 3, 2], [2, 1], [], [1], [3, 1, 4, 2], [-2, 0, 4], [2, 4, 3, 1], [1, 5, 4, 3, 2]], successor,
        [("                    next_perm = list(perm)\n"
          "                    next_perm[i], next_perm[j] = perm[j], perm[i]\n"
          "                    next_perm[i + 1:] = reversed(next_perm[i + 1:])\n"
          "                    return next_perm", "                    return swap_tail(perm, i, j)")])

    add("next_palindrome",
        "Input is the digits of a positive base-ten palindrome with no leading zero. Return the digit list of the smallest palindrome strictly larger than the input number. Length can increase. Preserve the input.",
        "def middle(digits):\n    return len(digits) // 2, (len(digits) - 1) // 2",
        "digit_list = list(data)",
        [[9, 9], [1, 2, 1], [9], [1, 9, 9, 1], [8], [9, 9, 9], [2, 3, 3, 2], [9, 9, 9, 9]], palindrome,
        [("    high_mid = len(digit_list) // 2\n    low_mid = (len(digit_list) - 1) // 2",
          "    high_mid, low_mid = middle(digit_list)")])

    add("to_base",
        "Input is [positive integer, radix] where radix is an integer from 2 to 36. Return the numeral as a string, most significant digit first, without a prefix or padding. Use digits 0 to 9 then capital letters A to Z.",
        'def digits():\n    return "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"',
        "num, b = data",
        [[26, 16], [5, 2], [35, 36], [36, 36], [8, 2], [343, 7], [321, 10], [191, 16]], numeral,
        [("string.digits + string.ascii_uppercase", "digits()")])

    def encode(data):
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"

    return {
        "tasks.json": encode(records), "reference.json": encode(refs),
        "sources.json": encode(dict(revision=COMMIT, files=sources)),
        "LICENSES/QuixBugs.txt": license_text,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    content = sys.stdin.buffer.read(2_000_000)
    if hashlib.sha256(content).hexdigest() != ZIP_SHA:
        raise ValueError("Unexpected source ZIP hash. Check the pinned archive before continuing.")
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        outputs = build(archive)
    for name, text in outputs.items():
        dest = HERE / name
        if args.check:
            if dest.read_bytes() != text.encode("utf-8"):
                raise ValueError("Different artifact: " + name)
        else:
            dest.write_bytes(text.encode("utf-8"))


if __name__ == "__main__":
    main()

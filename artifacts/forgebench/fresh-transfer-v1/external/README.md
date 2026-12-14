# Public challenge adaptations

These eight exercises form a separate descriptive cohort. They adapt public Python algorithms from [QuixBugs](https://github.com/jkoppel/QuixBugs/tree/4257f44b0ff1181dedaedee6a447e133219fcebf), based on the Quixey Challenge. They are educational repair exercises. There is no claim that the faults came from production issues, pull requests or historical service failures. A model may have encountered the code, the fixes or similar exercises during training. Do not pool this cohort with the 24 newly authored tasks, or count it as eight independent repositories.

**Credit.** Copyright 2017-2019 James Koppel. The [unmodified upstream license](LICENSES/QuixBugs.txt) grants permission to modify and redistribute under its notice conditions. Retain that file with distributions of the adapted code. The underlying benchmark is described in the [authors’ paper](https://github.com/jkoppel/QuixBugs/blob/4257f44b0ff1181dedaedee6a447e133219fcebf/quixbugs.pdf).

## Source and transformations

The pinned revision is `4257f44b0ff1181dedaedee6a447e133219fcebf`. [sources.json](sources.json) records the file URL and SHA-256 of each of the eight original faulty programs, their eight corrected counterparts and the license. Each row below names the common filename in [python_programs](https://github.com/jkoppel/QuixBugs/tree/4257f44b0ff1181dedaedee6a447e133219fcebf/python_programs) and [correct_python_programs](https://github.com/jkoppel/QuixBugs/tree/4257f44b0ff1181dedaedee6a447e133219fcebf/correct_python_programs).

We selected small nonrecursive programs with bounded examples and a single differing line after adaptation. Both sides receive the same interface changes. Each entry point becomes `solve(data)`, parameters are unpacked from JSON, docstrings are omitted and a short read-only helper is extracted. The editable code contains the original fault. The [reference answers](reference.json) preserve the corresponding correction. This format introduces a second module for the benchmark harness. The original algorithms are single-file functions.

| File | Interface or helper adaptation | Independent expected-value calculation |
| --- | --- | --- |
| `max_sublist_sum.py` | Extract the comparison with the best sum | Enumerate contiguous slices, including the empty slice |
| `is_valid_parenthesization.py` | Extract the opening character check | Remove adjacent pairs to a fixed point |
| `bucketsort.py` | Extract histogram construction | Sort the supplied values |
| `lis.py` | Extract the search for extendible subsequences | Enumerate increasing index subsequences |
| `lcs_length.py` | Replace the zero-default counter with a dictionary lookup | Enumerate substrings of one string and test membership in the other |
| `next_permutation.py` | Extract the copy, swap and suffix reversal | Enumerate permutations and select the smallest greater tuple |
| `next_palindrome.py` | Copy digits before updates and extract central indexes | Scan successive integers for a palindrome |
| `to_base.py` | Replace the string module with the literal digit alphabet | Subtract powers of the base starting at the highest place |

The prompts, adaptation and checks were AI-assisted. [tasks.json](tasks.json) includes two visible and six withheld examples per task. Hidden means omitted from the candidate prompt during an episode. All examples and references are discoverable in this public artifact. The 64 input/output pairs were generated from newly chosen small inputs and separate oracles, without consulting the outputs of either upstream version. They do not reproduce the upstream test suite. An eight-example pass cannot establish correctness on arbitrary inputs.

## Reproduction

Run the following from this directory with Python 3.11 or later. The script verifies the archive digest, reads only the sixteen named Python files and license into memory, and compares regenerated artifacts byte for byte. It parses the adapted source with the standard library’s AST parser. It never imports or executes downloaded programs. Omitting `--check` regenerates the files.

```sh
curl -fsSL https://codeload.github.com/jkoppel/QuixBugs/zip/4257f44b0ff1181dedaedee6a447e133219fcebf | python3 -B adapt.py --check
```

ZIP SHA-256 is `0926648bc8bb4a027428785c5fbb8e36acae4555e4beec181934859d53298c62`. Hosting providers can repackage a source archive, so a changed archive digest requires checking the per-file hashes before updating any pin.


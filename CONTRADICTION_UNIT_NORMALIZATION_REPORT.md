# Contradiction Detection — Canonical Unit Normalization Report

**Baseline Commit:** `7029f0a47c731016dae5a64ccc7f4b11c8383652`

**Modified Tracked Files (Staged / Uncommitted):**
- `backend/app/services/contradiction_service.py`
- `tests/test_contradiction.py`

**Verification Artifacts (Untracked):**
- `CONTRADICTION_UNIT_NORMALIZATION_REPORT.md` (this report)

---

## 1. Root Cause Analysis

On baseline commit `7029f0a47c731016dae5a64ccc7f4b11c8383652`, `detect_numerical_conflict()` in `backend/app/services/contradiction_service.py` extracted measurements via `parse_measurement_unit()` and only compared items when `e_item.get("unit") == c_unit`. As a result, `140 milliseconds` (`ms`) vs `140 seconds` (`sec`) returned `CLEAN` despite a 1000x latency contradiction.

Subsequent independent auditing also surfaced three additional edge-case gaps in the first unit-normalization patch:
1. **Abbreviated gram (`g`):** `0.5 g` and `1 g` were not captured as mass measurements, causing `500 mg` vs `1 g` to miss the contradiction (`CLEAN`).
2. **SI vs IEC ambiguity (`GB` vs `GiB`):** Cross-unit data-size comparisons previously accepted both 1000-based and 1024-based factors on the same `KB`/`MB`/`GB`/`TB`/`PB` units and did not recognize `KiB`/`MiB`/`GiB`/`TiB`/`PiB`.
3. **Negative measurement signs:** `-10 ms` dropped its leading `-` sign due to `\b`, causing `-10 ms` vs `10 ms` to return `CLEAN`.

---

## 2. Implemented Fixes (`backend/app/services/contradiction_service.py`)

1. **Abbreviated Gram (`g`) & Extended Measurement Recognition (`CONTRADICTION_MEASUREMENT_PATTERN` & `_CONTRA_UNIT_ALIASES`):**
   - Recognizes case-sensitive lowercase `g` (`0.5 g`, `1 g`, `1000 g`) and maps `g` -> `gram` consistently with `gram`, `grams`, `mg`, `milligram`, and `kg`/`kilogram`.
   - Rejects uppercase `5G` (network generation terminology) because `g` is matched outside the `(?i:...)` block, and preserves `$4.2 M` currency handling because `m` also remains case-sensitive lowercase outside `(?i:...)`.
   - Continues supporting comma-separated thousands (`1,000 ms`, `1,024 KiB`) and `mg` / `milligram(s)` / `byte(s)`.

2. **Explicit SI Decimal vs IEC Binary Data-Size Units (`_SINGLE_SCALE_DIMENSIONS`):**
   - Replaced dual decimal/binary fallback with a single unambiguous `Decimal` scale table (`data_size`, base unit = `bytes`):
     - **SI decimal (`1000^k`):** `kb` (`10^3`), `mb` (`10^6`), `gb` (`10^9`), `tb` (`10^12`), `pb` (`10^15`).
     - **IEC binary (`1024^k`):** `kib` (`1024`), `mib` (`1024^2`), `gib` (`1024^3`), `tib` (`1024^4`), `pib` (`1024^5`), supporting both short (`GiB`) and long (`gibibytes`) aliases.
   - Example outcomes: `1 GB` vs `1000 MB` → `CLEAN`; `1 GB` vs `1024 MB` → `CONFLICT_DETECTED`; `1 GiB` vs `1024 MiB` → `CLEAN`; `1 GiB` vs `1 GB` → `CONFLICT_DETECTED`; `1 GiB` vs `512 MB` → `CONFLICT_DETECTED`; `1000 MB` vs `1024 MB` → `CONFLICT_DETECTED`; `10 GB` vs `20 GB` → `CONFLICT_DETECTED`.

3. **Signed Measurement Preservation (`_MEASUREMENT_START_BOUNDARY`, `extract_structured_numbers`, `_extract_item_decimal`):**
   - Matches signed numbers via `(?:(?<![\w.])[+-]?(?=\d)|\b(?=[A-Za-z]))`, preserving `-` before digits (`-10 ms`, `-0.5 g`, `-10000 microseconds`) while normalizing leading `+` (`+10 ms` -> `10ms`).
   - Leaves bullet prefixes (`- 10 ms`) positive because whitespace separates `-` from digits.
   - Prevents hyphenated ranges (`10-20 ms`) from misparsing `-20 ms` as negative because `'0'` before `'-'` fails `(?<![\w.])`.
   - Updates `_extract_item_decimal()` to parse signed `Decimal` values cleanly (`Decimal("-10")`).

4. **Strict Category & Dimension Isolation:**
   - Time (`ns`, `us`, `ms`, `sec`, `min`, `hr`, `day`, `week`), mass (`mg`, `gram`, `kg`), data size (`byte`, SI `kb..pb`, IEC `kib..pib`), length (`mm`, `cm`, `meter`, `km`), data rate, and frequency never cross-compare with each other, counted nouns (`users` vs `tickets`), currency (`$140 million`, `$4.2 M`), or unrelated metrics.

---

## 3. Regression Tests (`tests/test_contradiction.py`)

Updated and expanded `test_measurement_and_counted_noun_conflicts_with_unit_normalization()` and `test_canonical_unit_conversions_and_dimension_isolation()` to assert:
- Time cross-unit conflicts/equivalents (`140 ms` vs `140 seconds`, `1 second` vs `1000 ms`, `1 second` vs `2 seconds`, `1,000 ms` vs `1 sec`, `0 ms` vs `0 seconds`, `1.0005 s` vs `1000.5 ms`).
- Mass conversions and `5G` exclusion (`500 mg` vs `0.5 g` → `CLEAN`, `500 mg` vs `1 g` → `CONFLICT_DETECTED`, `1000 g` vs `1 kg` → `CLEAN`, `5G` not parsed as `gram`).
- Explicit SI vs IEC data sizes (`1 GB` vs `1000 MB` → `CLEAN`, `1 GB` vs `1024 MB` → `CONFLICT_DETECTED`, `1 GiB` vs `1024 MiB` → `CLEAN`, `1 GiB` vs `1 GB` → `CONFLICT_DETECTED`, `1 GiB` vs `512 MB` → `CONFLICT_DETECTED`, `1000 MB` vs `1024 MB` → `CONFLICT_DETECTED`).
- Signed negative measurements (`-10 ms` vs `10 ms` → `CONFLICT_DETECTED`, `-10 ms` vs `-10 ms` → `CLEAN`, `-10 ms` vs `-10000 microseconds` → `CLEAN`, `-10 ms` vs `-20 ms` → `CONFLICT_DETECTED`, `+10 ms` vs `10 ms` → `CLEAN`, bullet `- 10 ms` positive, range `10-20 ms` vs `-20 ms` → `CONFLICT_DETECTED`).
- Dimension, currency, and unrelated-metric isolation.

---

## 4. Validation Summary (Run After Final Edit)

- `pytest tests/test_contradiction.py -v`: **29 passed** (`exit 0`)
- `pytest tests/test_faithfulness.py -v`: **29 passed** (`exit 0`)
- `pytest tests/ -q`: **184 passed** (`exit 0`)
- `python tests/test_suite.py --ci`: **55/55 PASSED, 0 FAILED** (`exit 0`)
- `git diff --check`: **clean** (`exit 0`)

---

## 5. Remaining Limitations

1. **Variable calendar units (`month`, `year`):** Compare strictly within their own unit bucket rather than converting to fixed days due to variable month/leap-year lengths.
2. **Written word negatives (e.g. `minus 10 ms`):** Numeric sign support handles `-10 ms` / `+10 ms`; natural-language phrases like `minus 10 ms` are not parsed as negative signs.
3. **Sibling `faithfulness_service.py`:** Untouched per repository scope constraints.
4. **Standalone negative numbers without units (e.g. `-10` vs `10`):** Sign preservation applies to `CONTRADICTION_MEASUREMENT_PATTERN` measurements; bare `NUMERIC_VALUE_PATTERN` remains unsigned.

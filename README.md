# Grounded or Not?

Grounded or Not? is a command-line tool for reviewing AI-generated customer support answers against a reference policy. It reads two UTF-8 text files and produces a JSON report with a verdict, policy quotes, and an explanation for each extracted claim.

## Problem statement

A support answer can cite the right policy topic while changing a detail that matters to the customer. For example, it might turn a 30-day return window into 90 days or omit the requirement that returned products be unused. Reviewing claims individually makes it easier to see which details agree with the policy and which need a closer look.

## Features

- Extracts claims from sentences, bullets, and clearly independent clauses.
- Reports one of three verdicts for each claim: `supported`, `partially_supported`, or `unsupported`.
- Quotes relevant policy text with its starting line number, including evidence that contradicts a claim.
- Checks recognized numerical limits, units, timing, negation, and eligibility conditions.
- Produces deterministic results locally. The same inputs and code produce the same report.

## Tech stack

The project uses Python 3.11+ and the standard library. It uses `argparse` for CLI arguments, `pathlib` for file paths, `re` for text rules, `decimal.Decimal` for parsed quantities, `json` for reports, and `unittest` for automated tests. No external packages or API keys are required.

## Windows installation

1. Install Python 3.11 or later. If the installer offers an option to add Python to PATH, enable it. [Python downloads for Windows](https://www.python.org/downloads/windows/)
2. Download and extract the repository, or use your existing checkout. Open PowerShell in the folder containing this README.
3. Check that the terminal is using the intended Python version.

```powershell
python --version
```

The project runs directly from the repository root. If your Windows installation uses the Python launcher, use `py --version` to check the default interpreter and substitute `py` for `python` in the commands below.

## CLI usage

Run these commands from the repository root in PowerShell or a shell where `python` points to Python 3.11 or later.

```sh
python -m grounded_or_not --help
python -m grounded_or_not --policy examples/policy.txt --answer examples/supported.txt
python -m grounded_or_not --policy examples/policy.txt --answer examples/unsupported.txt
python -m grounded_or_not --policy examples/policy.txt --answer examples/partially_supported.txt
```

You can also run the CLI module directly. `--reference` is an alias for `--policy`.

```sh
python -m grounded_or_not.cli --reference examples/policy.txt --answer examples/supported.txt
```

To check your own inputs, replace both file paths. Quote paths that contain spaces. To see all three verdicts in a single report, use the bundled refund example.

```sh
python -m grounded_or_not --policy examples/refund_policy.txt --answer examples/answer.txt
```

A completed check writes JSON to standard output and exits with status `0`, including when claims are unsupported. An answer with no extracted claims produces `[]`. A missing, unreadable, invalid UTF-8, or blank input produces an error on standard error and exits with status `2`.

## Example inputs and output

[examples/policy.txt](examples/policy.txt) contains the following reference policy.

```text
Customers may return unused products within 30 days of delivery.
Refunds are issued to the original payment method after inspection.
Products that have been used are not eligible for return.
Return shipping costs are paid by the customer.
```

| Answer file | Claim | Verdict |
| --- | --- | --- |
| [supported.txt](examples/supported.txt) | Customers may return unused products within 30 days of delivery. | `supported` |
| [unsupported.txt](examples/unsupported.txt) | Customers may return used products within 90 days of delivery. | `unsupported` |
| [partially_supported.txt](examples/partially_supported.txt) | Customers may return products within 30 days of delivery. | `partially_supported` |

Checking `partially_supported.txt` against the return policy produces this JSON.

```json
[
  {
    "claim": "Customers may return products within 30 days of delivery.",
    "verdict": "partially_supported",
    "evidence": [
      {
        "text": "Customers may return unused products within 30 days of delivery.",
        "line": 1
      }
    ],
    "explanation": "The policy supports the main claim with these qualifiers: only unused products."
  }
]
```

Each report entry contains the original claim wording, its verdict, a list of source quotes, and a human-readable explanation. Evidence line numbers start at 1. The evidence list is empty when the checker finds no policy passage with a matching assertion.

## Architecture

```text
Policy and answer files → CLI → verification workflow → JSON report
                                 │
                                 ├─ Extract and normalize claims
                                 ├─ Extract and rank policy passages
                                 └─ Classify each claim against the passages
```

The CLI handles input and output. The checker coordinates the comparison through `verify_answer(policy, answer)`, which accepts two strings and returns JSON-ready dictionaries. Text processing, evidence selection, and classification have separate modules, so they can be tested without reading files or launching the CLI.

### Folder structure

```text
.
├── .gitignore
├── README.md
├── examples/
│   ├── policy.txt
│   ├── supported.txt
│   ├── unsupported.txt
│   ├── partially_supported.txt
│   ├── refund_policy.txt
│   └── answer.txt
├── grounded_or_not/
│   ├── __init__.py
│   ├── __main__.py     # Entry point for python -m grounded_or_not
│   ├── cli.py          # Argument parsing, file validation, and JSON output
│   ├── checker.py      # Verification workflow and result assembly
│   ├── text.py         # Claim extraction and text normalization
│   ├── evidence.py     # Policy passages, source lines, and relevance ranking
│   └── classifier.py   # Comparison rules, verdicts, and explanations
└── tests/
    ├── __init__.py     # Enables discovery from the repository root
    ├── test_text.py    # Text processing and evidence ranking
    ├── test_checker.py # Classification and verification workflow
    ├── test_regressions.py # Modality, condition direction, currencies, and names
    └── test_cli.py     # CLI output, examples, and input errors
```

### Classification algorithm

1. **Extract claims and passages.** Split the answer into sentences and bullets, then separate clearly independent clauses. Keep conditional wording with its assertion. For the policy, retain source text and starting line numbers.
2. **Rank evidence candidates.** Shared content words bring likely passages to the front. The classifier still checks lower-ranked passages for an applicable rule or conflict.
3. **Match the core assertion.** Require the same ordered terms after limited normalization. For example, the rules can recognize “customers may” and “you can” as equivalent in a permission statement. Word overlap alone cannot establish support.
4. **Compare details.** Check the type of statement, such as an obligation or permission, and whether it affirms or denies the action. Compare recognized amounts and currencies, units, limits, delivery or purchase deadlines, and conditions. A requirement, the absence of a requirement, and a prohibition express different meanings. The checker preserves the distinction between a prerequisite introduced by “only if” and a condition introduced by “if.”
5. **Assign the verdict.** Return `supported` when the assertion and qualifiers agree, `partially_supported` when the core assertion matches but a recognized qualifier is missing, and `unsupported` for contradictions, unverified additions, or a missing matching assertion.

## Testing

```sh
python -m unittest discover -v
```

The tests exercise claim extraction, evidence ranking, classification, and the actual CLI. They cover all three verdicts, numeric mismatches, direct contradictions, omitted restrictions, and empty or missing files.

## Known limitations

- Matching depends on wording and a limited set of normalization rules. A valid paraphrase can receive `unsupported`.
- The splitter handles common layouts. Long sentences with shared subjects, nested clauses, or pronouns can require manual review.
- The checker compares stated limits directly. A claim with a shorter return window can be flagged even when that window falls inside the policy's maximum.
- Currency comparison handles recognized symbols and units. The checker does not convert exchange rates or resolve which currency an ambiguous symbol represents.
- The checker preserves Unicode names. It compares their wording in context, with no general named-entity resolution for aliases, translations, or transliterations.
- Complex exceptions, implicit requirements, cross-references, and unfamiliar number formats can escape the rules. The verdicts reflect the evidence the checker can establish from the supplied text.

## Future improvements

- Build a human-labeled set of policy and answer pairs to measure which cases the rules handle reliably.
- Extend claim splitting and comparison for paraphrases, shared subjects, and references to earlier sentences.
- Improve handling of policy sections, nested exceptions, date ranges, and equivalent units.

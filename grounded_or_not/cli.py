"""Read input files and print a machine-readable verification report."""

import argparse
import json
from pathlib import Path
from typing import Sequence

from .checker import verify_answer


def _read_text(path: Path, label: str) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise ValueError(f"{label} file not found: {path}") from None
    except UnicodeError:
        raise ValueError(f"{label} file must contain UTF-8 text: {path}") from None
    except OSError as error:
        raise ValueError(f"Cannot read {label.lower()} file {path}: {error.strerror}") from None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check an AI-generated answer against a reference policy.",
    )
    parser.add_argument(
        "--policy", "--reference", type=Path, required=True, help="UTF-8 policy file",
    )
    parser.add_argument("--answer", type=Path, required=True, help="UTF-8 answer file")
    args = parser.parse_args(argv)

    try:
        policy = _read_text(args.policy, "Policy")
        answer = _read_text(args.answer, "Answer")
        results = verify_answer(policy, answer)
    except ValueError as error:
        parser.error(str(error))

    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

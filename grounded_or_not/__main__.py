"""Allow `python -m grounded_or_not`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())

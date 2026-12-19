"""Allow running the package via `python -m pr_code_reviewer`."""

from pr_code_reviewer.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

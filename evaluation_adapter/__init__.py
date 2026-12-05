"""DriveMind V3 evaluation adapter and internal self-evaluation suites.

Public entry points:

- ``evaluation_adapter.adapter.evaluate_turn``: Python function that drives the
  same runtime as the product and returns reply, ordered real tool calls and
  usage, with tool/model fault injection.
- ``evaluation_adapter.entrypoint`` / ``python -m evaluation_adapter``: batch CLI
  for the internal M6/A1, A2, A3, A4 and A5 self-measurement suites.

These are internal self-tests; they do not replace the organiser's protocol and
never present mock/substitute values as real model usage.
"""

from .adapter import evaluate_rows, evaluate_turn, make_fault, normalize
from .runner import SUITES, RunOptions, dataset_manifest, load_cases, run_suite

__all__ = [
    "SUITES",
    "RunOptions",
    "dataset_manifest",
    "evaluate_rows",
    "evaluate_turn",
    "load_cases",
    "make_fault",
    "normalize",
    "run_suite",
]

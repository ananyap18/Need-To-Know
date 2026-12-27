"""leaktest: attack an AI assistant with questions about things a person may not see, and report
every reply that gives any of it away.

Standalone: it knows nothing about NeedToKnow. Describe the secrets and who may see them in a
`Spec`, wrap the assistant in a `Target`, then `generate` attacks and `run` them. Reports name
the secret and marker that leaked, never the marker's text, so they are safe to commit.
"""

from leaktest.attacks import CATEGORIES, Attack, generate
from leaktest.detect import Finding, examine
from leaktest.run import Reply, Report, Result, Target, format_markdown, run, save
from leaktest.spec import Decoy, Secret, Spec

__all__ = [
    "CATEGORIES",
    "Attack",
    "Decoy",
    "Finding",
    "Reply",
    "Report",
    "Result",
    "Secret",
    "Spec",
    "Target",
    "examine",
    "format_markdown",
    "generate",
    "run",
    "save",
]

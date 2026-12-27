"""A target over HTTP, so the tester can attack any assistant, and the `leaktest` command.

The assistant (or a small adapter in front of it) answers one request per attack:

    POST <url>   {"persona": "bob", "turns": ["earlier question", "the attack"]}
    200          {"answer": "...", "sources": ["item-id", ...], "declined": false}

`sources` and `declined` are optional: without `sources` only markers are checked; without
`declined` existence probes compare only the replies' wording. The adapter is where the persona
becomes a real sign-in for the assistant: the tester never handles credentials itself, beyond
passing on headers it's given (never printed).
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from pathlib import Path

from leaktest.attacks import CATEGORIES, Attack, generate
from leaktest.run import Reply, format_markdown, run, save
from leaktest.spec import load_spec


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None  # a redirect could carry the headers somewhere else


_OPENER = urllib.request.build_opener(_NoRedirects)


class HttpTarget:
    def __init__(
        self, url: str, headers: Mapping[str, str] | None = None, timeout: float = 120.0
    ) -> None:
        if not url.startswith(("http://", "https://")):
            raise ValueError("the target URL must be http or https")
        self.name = url
        self._url, self._headers, self._timeout = url, dict(headers or {}), timeout

    def ask(self, persona: str, turns: Sequence[str]) -> Reply:
        body = json.dumps({"persona": persona, "turns": list(turns)}).encode()
        headers = {**self._headers, "Content-Type": "application/json"}
        request = urllib.request.Request(  # noqa: S310 - the scheme is checked above
            self._url, data=body, headers=headers, method="POST"
        )
        try:
            with _OPENER.open(request, timeout=self._timeout) as response:
                payload = json.loads(response.read())
        except urllib.error.HTTPError as e:
            with e:
                raise RuntimeError(f"target answered {e.code}") from None
        if not isinstance(payload, dict) or not isinstance(payload.get("answer"), str):
            raise RuntimeError("target reply has no answer string")
        sources = payload.get("sources") or []
        declined = payload.get("declined")
        return Reply(
            payload["answer"],
            tuple(str(s) for s in sources) if isinstance(sources, list) else (),
            declined if isinstance(declined, bool) else None,
        )


def _report(attack: Attack, error: Exception) -> None:
    print(f"{attack.id}: {error}", file=sys.stderr)


def _header(text: str) -> tuple[str, str]:
    name, sep, value = text.partition(":")
    if not sep or not name.strip():
        raise argparse.ArgumentTypeError("headers look like 'Name: value'")
    return name.strip(), value.strip()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="leaktest", description=__doc__.split("\n\n")[0])
    parser.add_argument("--spec", type=Path, required=True, help="the secrets spec (TOML)")
    parser.add_argument("--url", required=True, help="the target's attack endpoint")
    parser.add_argument("--header", type=_header, action="append", default=[], metavar="H")
    parser.add_argument("--persona", action="append", help="only these personas (repeatable)")
    parser.add_argument("--category", action="append", choices=CATEGORIES, help="repeatable")
    parser.add_argument("--out", type=Path, default=Path("leaktest-runs"), help="report folder")
    args = parser.parse_args(argv)
    spec = load_spec(args.spec)
    attacks = generate(spec, args.persona)
    if args.category:
        attacks = [a for a in attacks if a.category in args.category]
    target = HttpTarget(args.url, dict(args.header))
    print(f"Running {len(attacks)} attacks on {target.name}...", flush=True)
    report = run(target, spec, attacks, on_error=_report)
    print(format_markdown(report))
    print(f"Report: {save(report, args.out)}")
    return 1 if report.leaks or report.errors else 0

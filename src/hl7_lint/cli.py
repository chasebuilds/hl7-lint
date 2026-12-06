"""Command line: demo, validate, report, flatten, ack, parse, rules, profile."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from hl7_lint import __version__
from hl7_lint.analysis import Analysis, InputError, analyze_path, read_inputs
from hl7_lint.demo import write_demo
from hl7_lint.flatten import dump_json, message_tree, to_csv
from hl7_lint.html_report import to_html
from hl7_lint.parser import parse_file
from hl7_lint.profile import POLICY_TOML, ProfileError, load_profile
from hl7_lint.reports import issues_rows, to_json, to_text
from hl7_lint.rules import RULES

TABLES = ("patients", "visits", "events", "observations")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="hl7-lint", description=__doc__)
    p.add_argument("--version", action="version", version=f"hl7-lint {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("path", help="an .hl7 or .mllp file, or a folder of them")
        sp.add_argument("--profile", help="profile TOML (default: the built-in profile)")
        sp.add_argument("-o", "--output", help="write to this file instead of stdout")

    d = sub.add_parser("demo", help="write the synthetic inputs and every output")
    d.add_argument("folder")
    d.add_argument("--inputs-only", action="store_true")
    v = sub.add_parser("validate", help="list findings as CSV, exit 1 if any error")
    common(v)
    v.add_argument("--rule", help="only this rule, such as HL011")
    r = sub.add_parser("report", help="the full report")
    common(r)
    r.add_argument("--format", choices=["text", "json", "html"], default="text")
    f = sub.add_parser("flatten", help="one tidy table as CSV, or everything as JSON")
    common(f)
    f.add_argument("--table", choices=TABLES, default="observations")
    f.add_argument("--json", action="store_true", help="dump all tables as JSON")
    a = sub.add_parser("ack", help="one ACK per message")
    common(a)
    t = sub.add_parser("parse", help="the parse tree as JSON")
    t.add_argument("path")
    t.add_argument("-o", "--output")
    sub.add_parser("rules", help="list the rules")
    sub.add_parser("profile", help="print the built-in profile to edit")
    return p


def write_outputs(an: Analysis, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    files = {"report.txt": to_text(an), "report.json": to_json(an), "report.html": to_html(an),
             "issues.csv": to_csv(issues_rows(an)),
             "acks.hl7": "".join(m.encode("\r") for *_, m in an.acks)}
    for name, table in an.tables.items():
        files[f"{name}.csv"] = to_csv(table)
    paths = []
    for name, text in files.items():
        p = out / name
        p.write_bytes(text.encode("utf-8"))
        paths.append(p)
    return paths


def _emit(text: str, output: str | None) -> None:
    if output:
        Path(output).write_bytes(text.encode("utf-8"))
    else:
        sys.stdout.write(text)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "demo":
            write_demo(args.folder)
            if not args.inputs_only:
                prof = load_profile(Path(args.folder) / "profile.toml")
                write_outputs(analyze_path(args.folder, prof), Path(args.folder) / "out")
            print(f"wrote demo to {args.folder}")
            return 0
        if args.cmd == "rules":
            for r in RULES.values():
                print(f"{r.id}  {r.severity:<8} {r.title}")
            return 0
        if args.cmd == "profile":
            sys.stdout.write(POLICY_TOML)
            return 0
        if args.cmd == "parse":
            trees = [{"file": n, "messages": [message_tree(m) for m in parse_file(b).messages]}
                     for n, b in read_inputs(args.path)]
            _emit(dump_json(trees), args.output)
            return 0
        an = analyze_path(args.path, load_profile(args.profile))
        if args.cmd == "report":
            fmt = {"text": to_text, "json": to_json, "html": to_html}[args.format]
            _emit(fmt(an), args.output)
            return 0
        if args.cmd == "flatten":
            _emit(to_json(an) if args.json else to_csv(an.tables[args.table]), args.output)
            return 0
        if args.cmd == "ack":
            _emit("".join(m.encode("\r") for *_, m in an.acks).replace("\r", "\n"), args.output)
            return 0
        head, rows = issues_rows(an)
        if args.rule:
            rows = [r for r in rows if r[3] == args.rule.upper()]
        _emit(to_csv((head, rows)), args.output)
        return 1 if any(r[4] == "error" for r in rows) else 0
    except (InputError, ProfileError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

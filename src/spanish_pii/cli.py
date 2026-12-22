"""Command-line interface: ``spanish-pii scan | pseudonymize | restore | keygen``."""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__, _backend
from .detect import Kind, kinds_mask
from .files import Report, process_csv, process_parquet, process_text
from .pseudonymize import MIN_KEY_BYTES, Pseudonymizer, restore

_KEY_ENV = "SPANISH_PII_KEY"


def _detect_format(path: str, given: str) -> str:
    if given != "auto":
        return given
    suffix = Path(path).suffix.lower()
    if suffix in (".csv", ".tsv"):
        return "csv"
    if suffix in (".parquet", ".pq"):
        return "parquet"
    return "text"


def _split(value: str | None) -> list[str] | None:
    if value is None:
        return None
    return [x.strip() for x in value.split(",") if x.strip()]


def _read_key(args: argparse.Namespace) -> bytes:
    if args.key_file:
        key = Path(args.key_file).read_bytes().strip()
    else:
        env = os.environ.get(args.key_env)
        if not env:
            raise SystemExit(
                f"error: no key. Put it in the {args.key_env} environment variable or pass --key-file "
                "(create one with: spanish-pii keygen > key.txt), or use --redact."
            )
        key = env.encode("utf-8")
    if len(key) < MIN_KEY_BYTES:
        raise SystemExit(f"error: the key must be at least {MIN_KEY_BYTES} bytes long")
    return key


def _run(args: argparse.Namespace, pz: Pseudonymizer | None, output: str | None) -> Report:
    fmt = _detect_format(args.input, args.format)
    mask = kinds_mask(_split(args.kinds))
    columns = _split(getattr(args, "columns", None))
    if fmt == "csv":
        delimiter = args.delimiter or ("\t" if args.input.lower().endswith(".tsv") else ",")
        return process_csv(
            args.input,
            output,
            pz,
            columns=columns,
            header=not args.no_header,
            delimiter=delimiter,
            encoding=args.encoding,
            mask=mask,
        )
    if fmt == "parquet":
        return process_parquet(args.input, output, pz, columns=columns, mask=mask)
    return process_text(args.input, output, pz, encoding=args.encoding, mask=mask)


def _print_report(report: Report, as_json: bool) -> None:
    data = report.to_dict()
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return
    print(f"rows: {data['rows']}  backend: {data['backend']}")
    if not data["totals"]:
        print("nothing found")
        return
    for column, counts in data["columns"].items():
        found = ", ".join(f"{k} {n}" for k, n in counts.items())
        print(f"  {column}: {found}")
    print("total: " + ", ".join(f"{k} {n}" for k, n in data["totals"].items()))


def _cmd_scan(args: argparse.Namespace) -> int:
    report = _run(args, None, None)
    _print_report(report, args.json)
    return 0


def _cmd_pseudonymize(args: argparse.Namespace) -> int:
    key = None if args.redact else _read_key(args)
    pz = Pseudonymizer(
        key,
        redact=args.redact,
        kinds=_split(args.kinds),
        token_length=args.token_length,
        keep_map=args.map is not None,
    )
    report = _run(args, pz, args.output)
    if args.map:
        with open(args.map, "w", encoding="utf-8") as f:
            json.dump(pz.mapping, f, ensure_ascii=False, indent=0, sort_keys=True)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)
    if args.output != "-":
        _print_report(report, False)
    return 0


def _cmd_restore(args: argparse.Namespace) -> int:
    with open(args.map, encoding="utf-8") as f:
        mapping: dict[str, str] = json.load(f)
    with (
        open(args.input, encoding=args.encoding, newline="") as fin,
        open(args.output, "w", encoding=args.encoding, newline="") as fout,
    ):
        for line in fin:
            fout.write(restore(line, mapping))
    return 0


def _cmd_keygen(args: argparse.Namespace) -> int:
    print(secrets.token_hex(32))
    return 0


def build_parser() -> argparse.ArgumentParser:
    kinds = ", ".join(k.value for k in Kind)
    parser = argparse.ArgumentParser(
        prog="spanish-pii",
        description="Find and pseudonymize Spanish personal identifiers in CSV, Parquet and text files.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__} ({_backend.NAME})")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("input", help="input file ('-' for standard input, text only)")
        p.add_argument("--format", choices=("auto", "csv", "parquet", "text"), default="auto")
        p.add_argument("--kinds", help=f"comma-separated kinds to look for (default: all of {kinds})")
        p.add_argument("--columns", help="comma-separated columns to process (CSV and Parquet; default: all)")
        p.add_argument("--delimiter", help="CSV delimiter (default: ',' or tab for .tsv)")
        p.add_argument("--no-header", action="store_true", help="the CSV has no header row")
        p.add_argument("--encoding", default="utf-8")

    p_scan = sub.add_parser("scan", help="count identifiers without changing anything")
    common(p_scan)
    p_scan.add_argument("--json", action="store_true", help="print the report as JSON")
    p_scan.set_defaults(func=_cmd_scan)

    p_ps = sub.add_parser("pseudonymize", help="replace identifiers with keyed tokens")
    common(p_ps)
    p_ps.add_argument(
        "-o", "--output", required=True, help="output file ('-' for standard output, text only)"
    )
    p_ps.add_argument("--redact", action="store_true", help="replace with <KIND> instead; no key needed")
    p_ps.add_argument("--key-file", help="file holding the key (at least 16 bytes)")
    p_ps.add_argument(
        "--key-env", default=_KEY_ENV, help=f"environment variable holding the key (default {_KEY_ENV})"
    )
    p_ps.add_argument("--token-length", type=int, default=16, help="letters per token, 8 to 32 (default 16)")
    p_ps.add_argument("--map", help="write token -> value to this JSON file (it contains personal data)")
    p_ps.add_argument("--report", help="write the counts to this JSON file")
    p_ps.set_defaults(func=_cmd_pseudonymize)

    p_re = sub.add_parser("restore", help="put the values back using a map written by --map")
    p_re.add_argument("input")
    p_re.add_argument("-o", "--output", required=True)
    p_re.add_argument("--map", required=True)
    p_re.add_argument("--encoding", default="utf-8")
    p_re.set_defaults(func=_cmd_restore)

    p_key = sub.add_parser("keygen", help="print a new random 32-byte key in hex")
    p_key.set_defaults(func=_cmd_keygen)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        code: int = args.func(args)
    except (ValueError, OSError, ImportError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return code


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

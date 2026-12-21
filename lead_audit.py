#!/usr/bin/env python3
"""Match LinkedIn form responses to Salesforce person receipts, offline."""

import argparse
import csv
import json
import sys
from itertools import chain
from collections import Counter
from dataclasses import dataclass, field


class InputError(ValueError):
    """An input problem with a message safe to display."""


@dataclass
class Evidence:
    source: list = field(default_factory=list)
    salesforce: list = field(default_factory=list)
    attempts: list = field(default_factory=list)
    people: set = field(default_factory=set)
    flags: set = field(default_factory=set)


def records(path, label, columns):
    """Yield logical CSV record numbers and only the requested fields."""
    if not all(name.strip() for name in columns) or len(set(columns)) != len(columns):
        raise InputError(f"{label} needs distinct, nonblank column names")
    try:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh, strict=True)
            header = next(reader, [])
            if any(header.count(col) != 1 for col in columns):
                raise InputError(f"{label} needs exactly one of each mapped header")
            indexes = [header.index(col) for col in columns]
            for number, row in enumerate(reader, 2):
                if not row and len(header) == 1:
                    row = [""]
                if len(row) != len(header):
                    raise InputError(f"{label} record {number} has the wrong column count")
                yield number, [row[i] for i in indexes]
    except InputError:
        raise
    except (OSError, csv.Error, ValueError):
        raise InputError(f"Cannot read {label} as UTF-8 CSV") from None


def absent(value):
    return value.strip() in ("", "Unknown")


def review(item):
    flags = item.flags.copy()
    if "missing_response_id" not in flags:
        if not item.source:
            flags.add("outside_source")
        elif not item.salesforce:
            flags.add("no_salesforce_row")
        if len(item.source) > 1:
            flags.add("repeated_source")
        if len(item.attempts) > 1:
            flags.add("multiple_attempts")
        if len(item.people) > 1:
            flags.add("multiple_people")
    return {
        "source_rows": item.source,
        "salesforce_rows": item.salesforce,
        "attempt_rows": item.attempts,
        "person_count": len(item.people),
        "flags": sorted(flags),
    }


def reconcile(args):
    tables = [
        ("source", args.source, [args.source_id]),
        ("salesforce", args.salesforce, [args.crm_id, args.person_id]),
    ]
    if args.attempts is not None:
        tables.append(("attempts", args.attempts, [args.attempt_id]))
    groups = {}
    unkeyed = []
    counts = {}
    for label, path, columns in tables:
        counts[label] = 0
        for row, values in records(path, label, columns):
            counts[label] += 1
            response = values[0]
            if absent(response):
                # Unknown identifiers must never match one another.
                item = Evidence()
                item.flags.add("missing_response_id")
                unkeyed.append(item)
            else:
                if response not in groups:
                    groups[response] = Evidence()
                item = groups[response]
                if response != response.strip():
                    item.flags.add("response_whitespace")
            getattr(item, label).append(row)
            if label == "salesforce":
                person = values[1]
                if absent(person):
                    item.flags.add("missing_person_id")
                else:
                    if person != person.strip():
                        item.flags.add("person_whitespace")
                    if person in item.people:
                        item.flags.add("repeated_person_receipt")
                    item.people.add(person)
    if counts["source"] == 0:
        raise InputError("The source export contains no responses")
    cohort = [item for item in groups.values() if item.source]
    people = {p for item in cohort for p in item.people}
    details = []
    flags = Counter()
    for item in chain(groups.values(), unkeyed):
        row = review(item)
        flags.update(row["flags"])
        if row["flags"] or args.show_all:
            details.append(row)
    return {
        "rows": counts,
        "unique_source_responses": len(cohort),
        "source_responses_with_one_person_id": sum(len(i.people) == 1 for i in cohort),
        "distinct_person_ids_in_source_matches": len(people),
        "unkeyed_rows": len(unkeyed),
        "flags": dict(sorted(flags.items())),
        "details": details,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("source", help="CSV of LinkedIn responses")
    parser.add_argument("salesforce", help="CSV of Salesforce person receipts")
    parser.add_argument("--attempts", help="optional connector CSV, one row per attempt")
    for flag in ("source-id", "crm-id", "attempt-id", "person-id"):
        default = "person_id" if flag == "person-id" else "response_id"
        parser.add_argument("--" + flag, default=default, metavar="HEADER",
                            help=f"exact column name (default {default})")
    parser.add_argument("--all", dest="show_all", action="store_true",
                        help="include unflagged groups in details")
    args = parser.parse_args(argv)
    try:
        result = reconcile(args)
    except InputError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 1 if result["flags"] else 0


if __name__ == "__main__":
    sys.exit(main())

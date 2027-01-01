#!/usr/bin/env python3
"""Deterministic, local Home Assistant Core log summary. No network or raw log output."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
import re
import sys
from typing import BinaryIO

VERSION = '0.1.1'
MAX_LINE = 128 * 1024
MAX_BYTES = 100 * 1024 * 1024
ANSI = re.compile(r'\x1b\[[0-9;]*m')
HEADER = re.compile(
    r'^(?:\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})\s+)?'
    r'(?P<ts>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?)\s+'
    r'(?P<level>DEBUG|INFO|WARNING|WARN|ERROR|CRITICAL|FATAL|NOTSET)\s+'
    r'\([^\r\n)]*\)\s+\[(?P<namespace>[A-Za-z0-9_.-]{1,256})\]\s*(?P<message>.*)$'
)
COMPONENT = re.compile(r'^(homeassistant\.components|custom_components)\.([a-z0-9_]{1,48})(?:\.|$)')
LEVELS = {'WARNING', 'WARN', 'ERROR', 'CRITICAL', 'FATAL'}
PATTERNS = [(name, re.compile(p, re.I)) for name, p in [
    ('authentication', r'\b(authenticat\w*|unauthori[sz]ed|invalid credentials|login failed|invalid token)\b'),
    ('timeout', r'\b(timed?\s*out|timeout|time-out|deadline exceeded)\b'),
    ('connectivity', r'\b(connection (?:refused|reset|closed|failed|lost)|unreachable|dns failure|name resolution|no route|network error)\b'),
    ('unavailable', r'\b(unavailable|not available|offline)\b'),
    ('permissions', r'\b(permission denied|forbidden|access denied)\b'),
    ('configuration', r'\b(invalid config(?:uration)?|configuration error|validation error|invalid option|yaml error)\b'),
]]

class InputError(Exception):
    """An expected input error, with a fixed message safe to print."""


def classify(message: str) -> str:
    return next((name for name, pattern in PATTERNS if pattern.search(message)), 'other')


def source(namespace: str) -> str:
    match = COMPONENT.match(namespace)
    if match:
        prefix = 'core' if match[1] == 'homeassistant.components' else 'custom'
        return f'{prefix}:{match[2]}'
    return 'ha:core' if namespace.startswith('homeassistant.') else 'external'


def parse_stamp(raw: str) -> datetime:
    # Python 3.10 accepts only certain fraction lengths; normalize to six and
    # normalize basic UTC offsets before fromisoformat. No third-party library.
    raw = raw.replace(',', '.').replace('Z', '+00:00')
    raw = re.sub(r'\.(\d+)', lambda m: '.' + m[1][:6].ljust(6, '0'), raw, count=1)
    raw = re.sub(r'([+-]\d{2})(\d{2})$', r'\1:\2', raw)
    return datetime.fromisoformat(raw)


def scan(stream: BinaryIO) -> dict:
    totals = Counter()
    timestamps: Counter = Counter()
    first = last = None
    awareness = None
    parsed = skipped = oversized = decoded_replacement = lines = used = 0
    while True:
        raw = stream.readline(MAX_LINE + 1)
        if not raw:
            break
        lines += 1
        used += len(raw)
        if used > MAX_BYTES:
            raise InputError('Input exceeds 100 MiB; select a smaller log window.')
        if len(raw) > MAX_LINE:
            oversized += 1
            while raw and not raw.endswith(b'\n'):
                raw = stream.readline(MAX_LINE + 1)
                used += len(raw)
                if used > MAX_BYTES:
                    raise InputError('Input exceeds 100 MiB; select a smaller log window.')
            continue
        line = raw.decode('utf-8-sig' if lines == 1 else 'utf-8', errors='replace')
        if '\ufffd' in line:
            decoded_replacement += 1
        match = HEADER.match(ANSI.sub('', line).rstrip('\r\n'))
        if not match:
            skipped += 1
            continue
        try:
            stamp = parse_stamp(match['ts'])
        except ValueError:
            skipped += 1
            continue
        aware = stamp.utcoffset() is not None
        if awareness is not None and aware != awareness:
            raise InputError('Mixed timestamp styles; split timezone-aware and timezone-naive logs.')
        awareness = aware
        parsed += 1
        first = stamp if first is None else min(first, stamp)
        last = stamp if last is None else max(last, stamp)
        if match['level'] not in LEVELS:
            continue
        level = {'WARN': 'WARNING', 'FATAL': 'CRITICAL'}.get(match['level'], match['level'])
        key = (source(match['namespace']), classify(match['message']), level)
        totals[key] += 1
        timestamps[stamp.replace(second=0, microsecond=0)] += 1
    if not parsed:
        raise InputError('No supported Core log headers found; report not generated.')
    duration = (last - first).total_seconds()
    def rate(count: int) -> float | None:
        return round(count * 3600 / duration, 3) if duration > 0 else None
    start_minute = first.replace(second=0, microsecond=0)
    # Offset from earliest minute, with no absolute timestamp in exported data.
    timeline = [{'minute': int((stamp-start_minute).total_seconds() // 60), 'count': count}
                for stamp, count in sorted(timestamps.items())]
    buckets = [{'source': key[0], 'category': key[1], 'level': key[2], 'count': count,
                'per_observed_hour': rate(count)} for key, count in sorted(totals.items())]
    return {'schema': 1, 'coverage': {'lines': lines, 'parsed_headers': parsed,
            'unrecognized_or_continuation': skipped, 'oversize_lines': oversized,
            'replacement_character_lines': decoded_replacement,
            'observed_span_seconds': duration, 'timestamp_style': 'aware' if awareness else 'naive'},
            'event_count': sum(totals.values()), 'per_observed_hour': rate(sum(totals.values())),
            'groups': buckets, 'relative_minute_counts': timeline}


def compare(before: dict, after: dict) -> dict:
    def index(report):
        return {(g['source'], g['category'], g['level']): g for g in report['groups']}
    b, a = index(before), index(after)
    def rate(report, count):
        span = report['coverage']['observed_span_seconds']
        return round(count * 3600 / span, 3) if span else None
    changes = []
    for key in sorted(b.keys() | a.keys()):
        bc, ac = b.get(key, {}).get('count', 0), a.get(key, {}).get('count', 0)
        br, ar = rate(before, bc), rate(after, ac)
        changes.append({'source': key[0], 'category': key[1], 'level': key[2],
                        'before_count': bc, 'after_count': ac,
                        'before_per_observed_hour': br, 'after_per_observed_hour': ar,
                        'delta_per_observed_hour': round(ar - br, 3) if ar is not None and br is not None else None})
    return {'schema': 1, 'before': before, 'after': after, 'changes': changes,
            'caveat': 'Compare equivalent logging settings and activity; observed span is not uptime; patterns are not causes.'}


def anonymize(report: dict) -> dict:
    """Hide source labels with deterministic aliases local to this report."""
    import copy
    result = copy.deepcopy(report)
    lists = [result['groups']] if 'groups' in result else [result['before']['groups'], result['after']['groups'], result['changes']]
    names = sorted({group['source'] for groups in lists for group in groups})
    aliases = {name: f'source-{idx:03d}' for idx, name in enumerate(names, 1)}
    seen = set()
    for groups in lists:
        for group in groups:
            if id(group) not in seen:
                seen.add(id(group))
                group['source'] = aliases[group['source']]
    result['source_labels'] = 'anonymous; aliases valid within this report only'
    return result


def read_path(path: str) -> dict:
    if path == '-':
        return scan(sys.stdin.buffer)
    with open(path, 'rb') as stream:
        return scan(stream)


def display(report: dict) -> None:
    def rate(v):
        return 'n/a' if v is None else f'{v:.3f}/h'
    if 'changes' in report:
        for name in ('before', 'after'):
            r = report[name]
            print(f"{name}: {r['event_count']} events, {rate(r['per_observed_hour'])}, observed span {r['coverage']['observed_span_seconds']:.1f}s")
        for g in report['changes']:
            print(f"{g['source']} {g['category']} {g['level']}: {g['before_count']} -> {g['after_count']} ({rate(g['before_per_observed_hour'])} -> {rate(g['after_per_observed_hour'])})")
        print(report['caveat'])
    else:
        c = report['coverage']
        print(f"Parsed {c['parsed_headers']}/{c['lines']} headers; observed span {c['observed_span_seconds']:.1f}s; {report['event_count']} warning/error events ({rate(report['per_observed_hour'])}).")
        print(f"Unrecognized/continuation: {c['unrecognized_or_continuation']}; oversize: {c['oversize_lines']}; replacement characters: {c['replacement_character_lines']}")
        for g in report['groups']:
            print(f"{g['count']:5d}  {g['source']}  {g['category']}  {g['level']}  {rate(g['per_observed_hour'])}")
        print('Relative minute counts:', ', '.join(f"{x['minute']}m:{x['count']}" for x in report['relative_minute_counts']) or 'none')
        print('Heuristic categories are not root causes. Review before sharing.')


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', action='version', version=VERSION)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('scan', 'compare'):
        p = sub.add_parser(name)
        p.add_argument('log' if name == 'scan' else 'before')
        if name == 'compare':
            p.add_argument('after')
        p.add_argument('--json', action='store_true')
        p.add_argument('--anonymous', action='store_true', help='replace source labels with report-local aliases')
    args = parser.parse_args(argv)
    try:
        if args.command == 'scan':
            report = read_path(args.log)
        else:
            if args.before == args.after == '-':
                raise InputError('Only one comparison input may be stdin.')
            report = compare(read_path(args.before), read_path(args.after))
    except InputError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, OverflowError):
        print('Could not read log or timestamp; check input format and accessibility.', file=sys.stderr)
        return 2
    if args.anonymous:
        report = anonymize(report)
    if args.json:
        print(json.dumps(report, ensure_ascii=True, indent=2))
    else:
        display(report)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

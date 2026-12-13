#!/usr/bin/env python3
"""Command-line interface. Run with --help, or see SKILL.md."""
import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path
from brief import Brief, check, dump, read
from search import solve
from audit import audit, pack, unpack
from massing import build
from draw import html, svg, view_option


def parser():
    p = argparse.ArgumentParser(description='Generate and audit schematic room layouts and 3D studies.')
    sub = p.add_subparsers(dest='cmd', required=True)
    for action, helptext in [('check', 'Validate a brief and optionally audit coordinates'),
                            ('solve', 'Search for new plans and render the shortlist'),
                            ('render', 'Recheck and render saved coordinates without searching')]:
        s = sub.add_parser(action, help=helptext)
        s.add_argument('brief', type=Path, help='v1 brief JSON')
        if action != 'check':
            s.add_argument('--out', type=Path, required=True, help='New or empty output directory')
        if action == 'solve':
            s.add_argument('--count', type=int, default=3, help='Requested shortlist length, 1–26')
            s.add_argument('--seed', type=int, default=11, help='Reproducible random seed')
            s.add_argument('--attempts', type=int, default=84, help='Network trial budget per level')
            s.add_argument('--nodes', type=int, default=225, help='Partial layouts visited per trial')
        else:
            s.add_argument('--plans', type=Path, required=action == 'render', help='Saved placements JSON')
            s.add_argument('--option', help='Process one option ID from the saved placements')
    return p


def main():
    args = parser().parse_args()
    start = time.perf_counter()
    b = Brief(read(args.brief))
    meta = dict(mode=args.cmd, units=b.units, grid=b.g, count_area=sorted(b.count), weights=b.weights)
    if args.cmd != 'check':
        check(not args.out.exists() or (args.out.is_dir() and not any(args.out.iterdir())),
              'Choose a new or empty output directory to avoid mixing revisions')
    if args.cmd == 'solve':
        check(1 <= args.count <= 26 and args.nodes > 0 and args.attempts > 0, 'Use count 1–26 and positive search limits')
        stats = Counter()
        layouts = solve(b, args.count, args.seed, args.attempts, args.nodes, stats)
        meta.update(seed=args.seed, requested=args.count, attempts=args.attempts, nodes_per_trial=args.nodes,
                    search=dict(stats), search_seconds=round(time.perf_counter()-start, 3))
        options = {chr(65+i): (f'Concept {i+1:02}', layout) for i, layout in enumerate(layouts)}
        if len(layouts) < args.count:
            meta['warning'] = 'Bounded search found fewer distinct layouts than requested. Feasibility remains open.'
            print(meta['warning'], file=sys.stderr)
        if not layouts:
            print(json.dumps(meta, indent=2))
            print('No layouts returned. Try another seed, raise --attempts and --nodes, or review constraints.', file=sys.stderr)
            return 3
    elif args.plans:
        options = unpack(b, read(args.plans))
        if args.option:
            check(args.option in options, f'Unknown option {args.option}')
            options = {args.option: options[args.option]}
    else:
        check(not args.option, '--option requires --plans')
        print(json.dumps(dict(status='Input checks passed. Search feasibility untested.',
                              rooms={k: len(l.rooms) for k, l in b.levels.items()}, **meta), indent=2))
        return 0
    reports = {}
    for code, (title, layout) in options.items():
        try:
            reports[code] = audit(b, layout)
        except ValueError as e:
            raise ValueError(f'Option {code} / {e}') from e
    if args.cmd == 'check':
        print(json.dumps(dict(status='Passed configured layout checks', options=reports, **meta), indent=2))
        return 0
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    views = []
    placements = []
    for code, (title, layout) in options.items():
        report = reports[code]
        placements.append(pack(b, layout, code, title))
        scene, binary = build(b, layout)
        report['model'] = scene
        (out/f'{code}.glb').write_bytes(binary)
        sheets = {}
        for k, l in b.levels.items():
            sheets[k] = svg(b, l, layout[k], code)
            (out/f'{code}-{k}.svg').write_text(sheets[k], encoding='utf8')
        views.append(view_option(b, code, title, layout, report, scene, binary, sheets))
        print(f"{code}   {title}   |   counted {report['counted']:g} {b.units}²   |   "
              f"enclosed wall {report['metrics']['perimeter']:g} {b.units}   |   "
              f"modeled enclosed {scene['enclosed']:g} {b.units}²")
    dump(out/'brief.json', b.raw)
    dump(out/'plans.json', dict(version=1, options=placements))
    dump(out/'audit.json', dict(options=reports, **meta))
    (out/'study.html').write_text(html(b, views), encoding='utf8')
    print((out/'study.html').resolve())
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, OverflowError) as e:
        print(f'Error: {e}', file=sys.stderr)
        sys.exit(2)

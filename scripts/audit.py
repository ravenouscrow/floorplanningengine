"""Authorize only measured, complete layouts. Search and imported placements share these checks."""
from brief import (SIDES, blocked, cells, check, contact, front, overlaps, physical,
                   validate_tiles)
from collections import Counter
from itertools import combinations
import re

DIRECTIONS = ((0, -1), (1, 0), (0, 1), (-1, 0))


def edges(shape):
    """Directed unit edges, with solid to the left."""
    for x, y in sorted(shape):
        corners = ((x, y), (x+1, y), (x+1, y+1), (x, y+1), (x, y))
        for i, (u, v) in enumerate(DIRECTIONS):
            if (x+u, y+v) not in shape:
                yield corners[i], corners[i+1]


def pockets(shape, zone, keep):
    empty = cells(zone)-shape
    # Excluded rectangles are deliberate open areas, not trapped residual area.
    x, y, w, h = zone
    todo = [p for p in empty if p[0] in (x, x+w-1) or p[1] in (y, y+h-1)]
    for rect in keep:
        todo.extend(cells(rect) & empty)
    while todo:
        p = todo.pop()
        if p in empty:
            empty.remove(p)
            todo.extend((p[0]+i, p[1]+j) for i, j in DIRECTIONS)
    return len(empty)


def side_error(k, r, a, others):
    if r.get('clear') or r.get('exterior'):
        lost = {blocked(a, q) for q in others.values()}
        if lost.intersection(r.get('clear', [])):
            return f'{k} blocked required side'
        if r.get('exterior') and not set(SIDES)-lost:
            return f'{k} no full exterior side'
    if 'free_any' in r and not set(r['free_any'])-{blocked(a, q, True) for q in others.values()}:
        return f'{k} no free side in {r["free_any"]}'
    if 'foremost' in r:
        f = r['foremost']
        d = f['side']
        if any(front(a, d) >= front(q, d) for name, q in others.items() if name not in f.get('except', [])):
            return f'{k} must lead strictly on {d}'
    return ''


def partial_error(l, placed, tiles):
    all_rects = {**tiles, **placed}
    for a, c in l.avoid:
        if a in placed and c in placed and contact(placed[a], placed[c]):
            return f'{a} and {c} share a prohibited edge'
    for a, others, d in l.joins:
        if a in placed and all(o in placed for o in others):
            if not any(contact(placed[a], placed[o]) >= d for o in others):
                return f'{a} needs {l.b.length(d):g} {l.b.units} beside one of {",".join(others)}'
    for k, a in placed.items():
        msg = side_error(k, l.rooms[k], a, {n: q for n, q in all_rects.items() if n != k})
        if msg:
            return msg
    return ''


def groups(l, placed, tiles, exclude=()):
    shapes = {k: set() for k in ('main', 'garage', 'outdoor')}
    for k, r in placed.items():
        if k not in exclude:
            shapes[l.rooms[k]['kind']].update(cells(r))
    if 'walk' not in exclude:
        for t in tiles:
            shapes['main'].update(cells(t))
    return shapes


def inspect_level(l, placed, tiles, stacks, below):
    b = l.b
    check(l.rooms.keys() == placed.keys(), f'{l.id} missing or extra room IDs {sorted(l.rooms.keys()^placed.keys())}')
    validate_tiles(l, tiles)
    walk = {f'W{i+1}': t for i, t in enumerate(tiles)}
    blocks = {**placed, **walk}
    for k, r in l.rooms.items():
        a = placed[k]
        check(a[2:] in r['options'], f'{k} invalid size or orientation')
        check(r['pin'] is None or a[:2] == r['pin'], f'{k} anchor moved')
        check(l.fits(k, a), f'{k} outside zone or intersects keep_out')
        if 'stack' in r:
            check(stacks.setdefault(r['stack'], a) == a, f'{k} misaligned stack {r["stack"]}')
    for k, j in combinations(blocks, 2):
        check(not overlaps(blocks[k], blocks[j]), f'{l.id} {k} overlaps {j}')
    msg = partial_error(l, placed, walk)
    check(not msg, f'{l.id} {msg}')
    shapes = groups(l, placed, tiles)
    enclosed = shapes['main'] | shapes['garage']
    all_cells = enclosed | shapes['outdoor']
    if l.below:
        check(all_cells <= below, f'{l.id} extends beyond enclosed floor below')
    lengths = {k: 0 for k in placed}
    access = {}
    clear = {}
    adj = []
    for k, r in l.rooms.items():
        a = placed[k]
        clear[k] = [s for s in SIDES if all(blocked(a, q) != s for o, q in blocks.items() if o != k)]
        if r['kind'] != 'outdoor':
            lengths[k] = b.length(sum((i+u, j+v) not in enclosed for i, j in cells(a) for u, v in DIRECTIONS))
        via = r['via']
        candidates = walk if via == 'walk' else ({} if via == 'none' else {via: placed[via]})
        access[k] = {j: b.length(contact(a, q)) for j, q in candidates.items()
                   if contact(a, q) >= (l.tile if via == 'walk' else r['min_edge'])}
        check(via == 'none' or access[k], f'{k} missing required access via {via}')
    for a, others, d in l.joins:
        adj.append(dict(room=a, minimum=b.length(d), contacts={c: b.length(contact(placed[a], placed[c])) for c in others}))
    areas = {k: len(v) for k, v in shapes.items()}
    areas['walk'] = len(tiles)*l.tile**2
    areas['main'] -= areas['walk']
    areas = {k: b.area(n) for k, n in areas.items()}
    counted = physical(sum(v for k, v in areas.items() if k in b.count))
    check(counted <= l.spec.get('max_area', float('inf'))+1e-8, f'{l.id} exceeds area cap')
    holes = b.area(pockets(all_cells, l.zone, l.keep))
    check(not b.raw.get('no_voids') or holes == 0, f'{l.id} trapped unassigned area')
    metrics = dict(perimeter=b.length(sum(1 for _ in edges(enclosed))), circulation=areas['walk'],
                 voids=holes, exposure=sum(lengths[k] for k, r in l.rooms.items() if r.get('limit_exposure')),
                 views=sum(1 for k, r in l.rooms.items() if 'prefer_side' in r and r['prefer_side'] not in clear[k]))
    report = dict(areas=areas, counted=counted, enclosed=b.area(len(enclosed)), footprint=b.area(len(all_cells)),
                outline=b.length(sum(1 for _ in edges(all_cells))), tile_count=len(tiles), access=access,
                clear_sides=clear, exposed_wall=lengths, adjacency=adj, metrics=metrics)
    return report, enclosed


def audit(b, layout):
    check(layout.keys() == b.levels.keys(), 'Level IDs do not match brief')
    result = {}
    below = None
    stacks = {}
    metrics = Counter()
    for k, l in b.levels.items():
        report, below = inspect_level(l, *layout[k], stacks, below)
        result[k] = report
        metrics.update(report['metrics'])
    counted = physical(sum(r['counted'] for r in result.values()))
    check(counted <= b.raw.get('max_area', float('inf'))+1e-8, 'Total area exceeds cap')
    delta = physical(counted-b.raw.get('target_area', counted))
    metrics['target'] = abs(delta)
    check(abs(delta) <= b.raw.get('tolerance', float('inf'))+1e-8, 'Outside required area band')
    return dict(levels=result, counted=counted, target_delta=delta if 'target_area' in b.raw else None,
                score=physical(sum(b.weights[k]*v for k, v in metrics.items())), metrics=dict(metrics))


def pack(b, layout, code, title):
    return dict(id=code, title=title, levels={k: dict(rooms={n: b.measure(p[n]) for n in b.levels[k].rooms},
        walk=[b.measure(t[:2]) for t in ts]) for k, (p, ts) in layout.items()})


def unpack(b, data):
    check(isinstance(data, dict) and set(data) == {'version', 'options'} and data['version'] == 1,
          'Expected v1 placements with version and options')
    check(isinstance(data['options'], list) and data['options'], 'No options to check')
    out = {}
    for opt in data['options']:
        check(isinstance(opt, dict) and {'id', 'levels'} <= opt.keys() <= {'id', 'levels', 'title'}, 'Option needs id and levels')
        code = opt['id']
        check(isinstance(code, str) and re.fullmatch('[A-Za-z0-9_-]{1,48}', code) and code.lower() not in
              [n.lower() for n in out], f'Duplicate or invalid option {code}')
        check(isinstance(opt['levels'], dict) and opt['levels'].keys() == b.levels.keys(), f'{code} invalid level IDs')
        title = opt.get('title', 'Option '+code)
        check(isinstance(title, str) and len(title) <= 100, 'Invalid option title')
        layout = {}
        for k, src in opt['levels'].items():
            check(isinstance(src, dict) and 'rooms' in src and set(src) <= {'rooms', 'walk'}
                  and isinstance(src['rooms'], dict) and isinstance(src.get('walk', []), list), f'{code}.{k} bad placement keys')
            for z in src['rooms'].values():
                check(isinstance(z, list) and len(z) == 4, 'Room needs [x,y,width,depth]')
            for z in src.get('walk', []):
                check(isinstance(z, list) and len(z) == 2, 'Tile needs [x,y]')
            layout[k] = ({n: b.xy(z, n) for n, z in src['rooms'].items()},
                       [(*b.xy(z, k), b.levels[k].tile, b.levels[k].tile) for z in src.get('walk', [])])
        out[code] = (title, layout)
    return out

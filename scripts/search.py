"""Bounded deterministic search over connected tile paths and rectangular room domains."""
import random
from collections import Counter
from itertools import combinations, islice
from brief import cells, contact, overlaps
from audit import audit, groups, partial_error, side_error


def touching(q, w, h, d):
    """All grid placements sharing a continuous edge of at least d cells with q."""
    x, y, s, t = q
    if min(h, t) >= d:
        for j in range(y+d-h, y+t-d+1):
            yield (x-w, j, w, h)
            yield (x+s, j, w, h)
    if min(w, s) >= d:
        for i in range(x+d-w, x+s-d+1):
            yield (i, y-h, w, h)
            yield (i, y+t, w, h)


def tile_shapes(n, styles, rand):
    if 'line' in styles or n < 3:
        yield [(0, j) for j in range(n)]
        if n > 1:
            yield [(j, 0) for j in range(n)]
    if n >= 3:
        for style in styles:
            if style == 'line':
                continue
            for flip in (1, -1):
                count = rand.randint(2, n-1)
                knee = count-1 if style == 'bend' else rand.randint(0, count-1)
                shape = [(0, i) for i in range(count)]+[(flip*j, knee) for j in range(1, n-count+1)]
                yield shape
                yield [(y, x) for x, y in shape]


def networks(l, fixed, rand, below, attempts):
    if not l.tile or l.fixed_tiles:
        yield l.fixed_tiles
        return
    t = l.tile
    x0, y0, w, h = l.zone
    needs = [a for k, a in fixed.items() if l.rooms[k]['via'] == 'walk']
    anchors = None
    if needs:
        anchors = [a[:2] for a in touching(needs[0], t, t, t)
                 if l.fits('walk', a) and not any(overlaps(a, q) for q in fixed.values())]
    high = min(l.hi, w*h//(t*t))
    lengths = list(range(l.lo, high+1))
    rand.shuffle(lengths)
    # Try straight, bent and branched paths. Give each length and axis a turn.
    pools = []
    for n in lengths:
        if 'walk' in l.b.count and l.minimum+l.b.area((n-l.lo)*t*t) > l.spec.get('max_area', float('inf'))+1e-8:
            continue
        for shape in tile_shapes(n, l.patterns, rand):
            lowx = min(i for i, j in shape)
            lowy = min(j for i, j in shape)
            offsets = [((i-lowx)*t, (j-lowy)*t) for i, j in shape]
            dx = max(i for i, j in offsets)+t
            dy = max(j for i, j in offsets)+t
            if dx > w or dy > h:
                continue
            if anchors is not None:
                origins = sorted({(u-i, v-j) for i, j in offsets for u, v in anchors
                                if x0 <= u-i <= x0+w-dx and y0 <= v-j <= y0+h-dy})
            else:
                cx, cy = w-dx, h-dy
                origins = {(x0+round(cx/2), y0+round(cy/2))}
                for _ in range(min(80, attempts*2)):
                    origins.add((x0+rand.randint(0, cx), y0+rand.randint(0, cy)))
                origins = sorted(origins)
            origins.sort(key=lambda p:abs(p[0]-x0-(w-dx)/2)/w+abs(p[1]-y0-(h-dy)/2)/h+rand.random()*.14)
            if origins:
                pools.append((len(set(i for i, j in shape)) > 1 and len(set(j for i, j in shape)) > 1, offsets, iter(origins)))
    pools.sort(key=lambda row:row[0])
    # Sample each length and axis before exhausting one set of origins.
    seen = set()
    while pools:
        pending = []
        for irregular, offsets, origins in pools:
            quota = 1 if irregular else 4
            for x, y in origins:
                ts = sorted(((x+i, y+j, t, t) for i, j in offsets), key=lambda q:(q[1], q[0]))
                if tuple(ts) in seen:
                    continue
                if any(not l.fits('walk', a) or any(overlaps(a, q) for q in fixed.values()) for a in ts):
                    continue
                if below is not None and any(not cells(a) <= below for a in ts):
                    continue
                if any(not any(contact(q, a) == t for a in ts) for q in needs):
                    continue
                if partial_error(l, fixed, {f'W{i}': a for i, a in enumerate(ts)}):
                    continue
                seen.add(tuple(ts))
                yield ts
                if len(seen) >= attempts:
                    return
                quota -= 1
                if not quota:
                    pending.append((irregular, offsets, origins))
                    break
        pools = pending


def domain(l, k, placed, walk, below):
    r = l.rooms[k]
    via = r['via']
    x, y, s, t = r['bounds']
    anchors = None
    if via == 'walk':
        anchors = (list(walk.values()), l.tile)
    elif via in placed:
        anchors = ([placed[via]], r['min_edge'])
    else:
        for a, others, d in l.joins:
            if a == k and all(j in placed for j in others):
                anchors = ([placed[j] for j in others], d)
                break
            if others == [k] and a in placed:
                anchors = ([placed[a]], d)
                break
    all_blocks = {**walk, **placed}
    candidates = []
    for w, h in r['options']:
        if r['pin'] is not None:
            options = [(*r['pin'], w, h)]
        elif anchors is not None:
            qs, d = anchors
            options = dict.fromkeys(a for q in qs for a in touching(q, w, h, d))
        else:
            options = ((i, j, w, h) for i in range(x, x+s-w+1) for j in range(y, y+t-h+1))
        for a in options:
            if not l.fits(k, a) or any(overlaps(a, q) for q in all_blocks.values()):
                continue
            if via == 'walk' and r['pin'] is not None and not any(contact(a, q) == l.tile for q in walk.values()):
                continue
            if below is not None and not cells(a) <= below:
                continue
            if side_error(k, r, a, all_blocks):
                continue
            candidates.append(a)
    return candidates


def fill(l, fixed, tiles, rand, below, budget, stats):
    walk = {f'W{i+1}': t for i, t in enumerate(tiles)}
    if below is not None and any(not cells(a) <= below for a in list(fixed.values())+tiles):
        return
    if partial_error(l, fixed, walk) or any(l.rooms[k]['via'] == 'walk' and not any(contact(a, t) == l.tile for t in tiles)
                                          for k, a in fixed.items()):
        return
    base = {}
    for k, r in l.rooms.items():
        if k not in fixed and (r['via'] == 'walk' or r['pin'] is not None or r['via'] in fixed):
            base[k] = domain(l, k, fixed, walk, below)
            if not base[k]:
                stats['no positions for '+k] += 1
                return
    remaining = budget
    placed = fixed.copy()
    keys = l.rooms.keys()

    def visit(domains):
        nonlocal remaining
        if remaining <= 0:
            return
        remaining -= 1
        stats['nodes'] += 1
        if len(placed) == len(keys):
            yield placed.copy()
            return
        available = {}
        for k, r in l.rooms.items():
            if k in placed:
                continue
            if r['via'] in l.rooms and r['via'] not in placed:
                continue
            if k in domains:
                available[k] = domains[k]
            elif (r['via'] in placed or not available or
                  any((k == a and all(n in placed for n in others)) or (others == [k] and a in placed)
                      for a, others, _ in l.joins)):
                available[k] = domain(l, k, placed, walk, below)
        if not available:
            return

        def order(k):
            r = l.rooms[k]
            anchored = any((k == a and all(c in placed for c in others)) or
                         (others == [k] and a in placed) for a, others, d in l.joins)
            return (0 if 'foremost' in r else 1, 0 if anchored else 1,
                    len(available[k])*(1+.18*rand.random()), -sum(k == v['via'] for v in l.rooms.values()))
        k = min(available, key=order)

        def cost(a):
            i, j, w, h = a
            shared = sum(contact(a, q) for q in placed.values())+sum(contact(a, q) for q in tiles)
            return 2*(w+h)-2*shared + rand.random()*(w+h)*.45
        for a in sorted(available[k], key=cost):
            if remaining <= 0:
                break
            placed[k] = a
            if not partial_error(l, placed, walk):
                reduced = {}
                for name, opts in domains.items():
                    if name in placed:
                        continue
                    opts = [q for q in opts if not overlaps(a, q)]
                    for source, others, d in l.joins:
                        if name == source and all(n in placed for n in others):
                            opts = [q for q in opts if any(contact(q, placed[n]) >= d for n in others)]
                        if name in others and source in placed and all(n in placed or n == name for n in others):
                            if not any(contact(placed[source], placed[n]) >= d for n in others if n != name):
                                opts = [q for q in opts if contact(placed[source], q) >= d]
                    if not opts:
                        break
                    reduced[name] = opts
                else:
                    yield from visit(reduced)
            del placed[k]
    yield from visit(base)


def signature(b, layout):
    """Neighborhood and relative order distinguish concepts even when dimensions change."""
    result = []
    for key, (p, ts) in layout.items():
        l = b.levels[key]
        for a, c in combinations(l.rooms, 2):
            x, y, w, h = p[a]
            u, v, s, t = p[c]
            dx, dy = (2*x+w)-(2*u+s), (2*y+h)-(2*v+t)
            result.append((contact(p[a], p[c]) > 0, ('E' if dx > 0 else 'W') if abs(dx) > abs(dy)
                           else ('N' if dy > 0 else 'S')))
        if ts:
            result.append((len({t[0] for t in ts}) == 1, len({t[1] for t in ts}) == 1))
        if len(l.rooms) <= 2:
            for k in l.rooms:
                x, y, w, h = p[k]
                result.append((w, h, int(3*(x+w/2)/b.size[0]), int(3*(y+h/2)/b.size[1])))
    return tuple(result)


def solve(b, count=3, seed=11, attempts=84, nodes=225, stats=None):
    stats = Counter() if stats is None else stats
    rand = random.Random(seed)
    levels = list(b.levels.values())
    best = {}
    max_plans = max(count*16, 36)
    # Bound total network trials including dependent upper floors.
    limit = attempts*len(levels)

    def explore(i, layout, stacks, below):
        if i == len(levels):
            try:
                report = audit(b, layout)
            except ValueError as e:
                stats[str(e)] += 1
                return
            stats['feasible'] += 1
            sig = signature(b, layout)
            if sig not in best or best[sig][0] > report['score']:
                best[sig] = (report['score'], layout.copy())
            return
        l = levels[i]
        support = below if l.below else None
        fixed = {}
        for k, r in l.rooms.items():
            if r.get('stack') in stacks:
                a = stacks[r['stack']]
                if a[2:] not in r['options'] or not l.fits(k, a):
                    return
                fixed[k] = a
            elif r['pin'] is not None and len(r['options']) == 1:
                fixed[k] = (*r['pin'], *r['options'][0])
        if any(overlaps(a, c) for a, c in combinations(fixed.values(), 2)):
            return
        trials = attempts if i == 0 else max(4, attempts//5)
        for tiles in networks(l, fixed, rand, support, trials):
            if stats['trials'] >= limit or stats['feasible'] >= max_plans:
                return
            stats['trials'] += 1
            cap = max(14, 4*count) if l.tile and not l.fixed_tiles else max_plans
            if i+1 < len(levels):
                cap = min(cap, 8)
            if i:
                cap = min(cap, 6)
            for p in islice(fill(l, fixed, tiles, rand, support, nodes, stats), cap):
                layout[l.id] = (p, tiles)
                aligned = {**stacks, **{r['stack']: p[k] for k, r in l.rooms.items() if 'stack' in r}}
                below_next = None
                if i+1 < len(levels) and levels[i+1].below:
                    shape = groups(l, p, tiles)
                    below_next = shape['main'] | shape['garage']
                explore(i+1, layout, aligned, below_next)
                del layout[l.id]
                if stats['feasible'] >= max_plans or (i+1 < len(levels) and stats['trials'] >= limit):
                    return
    explore(0, {}, {}, None)
    stats['distinct'] = len(best)
    pool = sorted(best, key=lambda s:best[s][0])
    selected = []
    while pool and len(selected) < count:
        def dist(s):
            return min((sum(a != c for a, c in zip(s, q))/max(1, len(s)) for q in selected), default=1)
        baseline = max(1, best[pool[0]][0])
        choice = min(pool, key=lambda s:best[s][0]/baseline-.38*dist(s))
        selected.append(choice)
        pool = [s for s in pool if dist(s) >= .08]
    return [best[s][1] for s in sorted(selected, key=lambda s:best[s][0])]

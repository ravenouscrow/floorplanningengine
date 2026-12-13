"""Read v1 JSON. All horizontal geometry uses integer grid cells internally."""
from pathlib import Path
import json
import math
import re

ROOT = Path(__file__).resolve().parents[1]
SIDES = 'SENW'


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    def unique(pairs):
        d = {}
        for k, v in pairs:
            check(k not in d, f'Duplicate JSON field {k!r}')
            d[k] = v
        return d
    return json.loads(Path(path).read_text(encoding='utf8'), object_pairs_hook=unique,
                      parse_constant=lambda s: check(False, f'Invalid number {s}'))


# Floor Plan Tool, Room Specifications C:F, in feet.
ROOM_LIMITS = {name.casefold(): (name, bounds)
               for name, bounds in read(ROOT/'references/room-dimensions.json').items()}


def check_dimensions(room, pair, units):
    keys = [room['id'], room.get('label', '')]
    matches = [ROOM_LIMITS[k.strip().casefold()] for k in keys if k.strip().casefold() in ROOM_LIMITS]
    if not matches:
        return
    name, (w0, w1, l0, l1) = matches[0]
    check(matches[0] == matches[-1], f"Conflicting room names {keys}")
    scale = 0.3048 if units == 'm' else 1
    x, y = pair
    def fits(w, length):
        return (w0*scale-1e-9 <= w <= w1*scale+1e-9 and
                l0*scale-1e-9 <= length <= l1*scale+1e-9)
    check(fits(x, y) or fits(y, x),
          f"{room['id']} ({name}) {x:g} × {y:g} {units} outside "
          f"{w0*scale:g}–{w1*scale:g} × {l0*scale:g}–{l1*scale:g} {units} in either orientation")


def dump(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)+'\n', encoding='utf8')


def schema_check(value):
    """Implement the small subset used by the bundled schema, offline."""
    root = read(ROOT/'references/brief.schema.json')

    def visit(v, s, loc):
        if '$ref' in s:
            s = root['$defs'][s['$ref'].split('/')[-1]]
        if 'enum' in s:
            check(type(v) is not bool and v in s['enum'], f"{loc} must be one of {s['enum']}")
            return
        t = s['type']
        if t == 'number':
            check(type(v) in (float, int) and math.isfinite(v), f'{loc} must be a finite number')
        else:
            check(type(v) is dict(object=dict, array=list, integer=int, string=str, boolean=bool)[t],
                  f'{loc} must be {t}')
        if t == 'object':
            for k in s['required']:
                check(k in v, f'{loc}.{k} required')
            for k, item in v.items():
                check(k in s['properties'], f'{loc}.{k} unknown field')
                visit(item, s['properties'][k], loc+'.'+k)
        elif t == 'array':
            check(s['minItems'] <= len(v) <= s.get('maxItems', math.inf), f'{loc} invalid array length')
            for i, item in enumerate(v):
                visit(item, s['items'], f'{loc}[{i}]')
        elif t == 'string':
            check(s.get('minLength', 1) <= len(v.strip()) <= s.get('maxLength', math.inf)
                  and re.fullmatch(s.get('pattern', r'[^\x00-\x1f]+'), v), f'{loc} invalid text or ID')
        elif t in ('integer', 'number'):
            check(v >= s.get('minimum', 0) and v > s.get('exclusiveMinimum', -1), f'{loc} out of range')
    visit(value, root, 'brief')


def cells(r):
    x, y, w, h = r
    return {(i, j) for i in range(x, x+w) for j in range(y, y+h)}


def inside(a, b):
    x, y, w, h = a
    u, v, s, t = b
    return u <= x and v <= y and x+w <= u+s and y+h <= v+t


def overlaps(a, b):
    x, y, w, h = a
    u, v, s, t = b
    return x < u+s and u < x+w and y < v+t and v < y+h


def contact(a, b):
    x, y, w, h = a
    u, v, s, t = b
    if x+w == u or u+s == x:
        return max(0, min(y+h, v+t)-max(y, v))
    if y+h == v or v+t == y:
        return max(0, min(x+w, u+s)-max(x, u))
    return 0


def blocked(a, b, immediate=False):
    """Side of A whose outward projection meets B, or '' for diagonal separation."""
    x, y, w, h = a
    u, v, s, t = b
    if x < u+s and u < x+w:
        if v+t <= y and (not immediate or v+t == y):
            return 'S'
        if v >= y+h and (not immediate or v == y+h):
            return 'N'
    if y < v+t and v < y+h:
        if u+s <= x and (not immediate or u+s == x):
            return 'W'
        if u >= x+w and (not immediate or u == x+w):
            return 'E'
    return ''


def front(a, d):
    x, y, w, h = a
    return {'W': x, 'S': y, 'E': -x-w, 'N': -y-h}[d]


def physical(n):
    return round(n, 9)


class Brief:
    def __init__(self, data):
        schema_check(data)
        self.raw = data
        self.g = data['grid']
        self.units = data['units']
        self.size = self.xy(data['site'], 'site')
        self.box = (0, 0, *self.size)
        check(min(self.size) > 0 and math.prod(self.size) <= 100000, 'Site exceeds 100,000 cells. Crop the boundary or use a coarser grid.')
        self.count = set(data.get('count_area', ['main', 'garage', 'walk']))
        self.weights = dict(perimeter=1, circulation=.15, voids=4, target=1, exposure=1, views=4)
        self.weights.update(data.get('weights', {}))
        self.levels = {}
        self.by_stack = {}
        self.default_contact = data.get('contact', self.g)
        check('tolerance' not in data or 'target_area' in data, 'tolerance requires target_area')
        for spec in data['levels']:
            key = spec['id']
            check(key.lower() not in {n.lower() for n in self.levels}, f'Duplicate level {key}')
            level = Level(self, spec)
            self.levels[key] = level
        check(not next(iter(self.levels.values())).below, 'First level cannot use within_below')
        for k, group in self.by_stack.items():
            check(len(group) > 1, f'Stack {k} needs at least two levels')
            choices = set.intersection(*(set(r['options']) for r in group))
            pins = {r['pin'] for r in group if r['pin'] is not None}
            check(len(pins) <= 1 and choices, f'Incompatible anchors or sizes for stack {k}')
            for r in group:
                r['options'] = sorted(choices)
                if pins:
                    r['pin'] = next(iter(pins))
        for level in self.levels.values():
            level.preflight()
        min_total = sum(l.minimum for l in self.levels.values())
        check(min_total <= data.get('max_area', math.inf)+1e-8, f'Program minimum area {min_total:g} exceeds total cap')
        if 'tolerance' in data:
            check(min_total <= data['target_area']+data['tolerance']+1e-8, 'Program minimum exceeds target band')
        self.stories = data.get('massing') or [
            dict(source=k, height=10 if self.units == 'ft' else 3,
                 floor=(1 if self.units == 'ft' else .3) if i else 0)
            for i, k in enumerate(self.levels)]
        for i, story in enumerate(self.stories):
            key = story['source']
            check(key in self.levels, f'Unknown massing source {key}')
            check(i > 0 or not story.get('floor'), 'First story starts at zero. Omit floor or set it to 0.')
            excluded = set(story.get('exclude', []))
            level = self.levels[key]
            check(excluded <= level.rooms.keys() | ({'walk'} if level.tile else set()), f'Unknown exclusion in story {i+1}')
            check(level.rooms.keys()-excluded or (level.tile and 'walk' not in excluded), f'Empty story {i+1}')

    def xy(self, p, where):
        check(isinstance(p, (list, tuple)) and len(p) in (2, 4), f'{where} needs 2 or 4 numbers')
        check(all(type(n) in (float, int) and n >= 0 and math.isfinite(n) for n in p), f'{where} invalid coordinate')
        a = tuple(round(n/self.g) for n in p)
        check(all(abs(n/self.g-i) < 1e-7 for n, i in zip(p, a)), f'{where} {p} must align to {self.g:g} {self.units} grid')
        return a

    def length(self, n):
        return physical(n*self.g)

    def area(self, n):
        return physical(n*self.g*self.g)

    def measure(self, r):
        return [self.length(n) for n in r]

    def edge(self, n):
        return max(1, math.ceil(n/self.g-1e-9))


class Level:
    def __init__(self, b, s):
        self.b, self.spec, self.id = b, s, s['id']
        self.below = s.get('within_below', False)
        self.zone = b.xy(s['zone'], self.id) if 'zone' in s else b.box
        self.keep = [b.xy(r, 'keep_out') for r in s.get('keep_out', [])]
        for z in [self.zone]+self.keep:
            check(inside(z, b.box) and min(z[2:]) > 0, f'{self.id} invalid zone or keep_out {z}')
        walk = s.get('walk', {})
        self.tile = b.xy([walk['size']]*2, 'walk.size')[0] if walk else 0
        check(not walk or 0 < self.tile <= min(self.zone[2:]), f'{self.id} walkway does not fit level')
        check('fixed' not in walk or 'patterns' not in walk, 'Use walk.fixed or walk.patterns, not both')
        self.fixed_tiles = [(*b.xy(p, 'walk.fixed'), self.tile, self.tile) for p in walk.get('fixed', [])]
        self.lo = walk.get('min', len(self.fixed_tiles) or int(bool(walk)))
        self.hi = walk.get('max', len(self.fixed_tiles) or (12 if walk else 0))
        self.patterns = walk.get('patterns', ['line', 'bend', 'branch'])
        check(self.hi <= 256, f'{self.id} use at most 256 walkway tiles')
        check(self.lo <= self.hi and (not self.fixed_tiles or self.lo <= len(self.fixed_tiles) <= self.hi),
              f'{self.id} invalid walkway range')
        self.rooms = {}
        stacks = set()
        for raw in s['rooms']:
            r = raw.copy()
            k = r['id']
            check(k not in self.rooms and k != 'walk' and not re.fullmatch('W[0-9]+', k), f'{self.id} duplicate or reserved ID {k}')
            r.setdefault('kind', 'main')
            r.setdefault('via', 'walk' if self.tile else 'none')
            check(r['via'] != 'walk' or self.tile, f'{k} needs a walk specification')
            check(r['via'] != 'none' or not self.tile, f'{k} must reach this level’s walk network')
            check(k != 'none', 'none is a reserved ID')
            r['min_edge'] = b.edge(r.get('contact', b.default_contact))
            if r['via'] == 'walk':
                check('contact' not in r or r['min_edge'] <= self.tile, f'{k} contact exceeds tile side')
            if r['via'] == 'none':
                check('contact' not in r, f'{k} contact needs an access parent')
            r['pin'] = b.xy(r['at'], k) if 'at' in r else None
            r['bounds'] = b.xy(r['zone'], k) if 'zone' in r else self.zone
            check(inside(r['bounds'], self.zone), f'{k} zone outside level')
            opts = []
            for pair in r['sizes']:
                check_dimensions(r, pair, b.units)
                p = b.xy(pair, k)
                check(min(p) > 0, f"{k} size smaller than grid")
                opts.append(p)
                if r.get('rotate', True):
                    opts.append(p[::-1])
            r['options'] = list(dict.fromkeys(opts))
            if 'stack' in r:
                st = r['stack']
                check(st not in stacks, f'Duplicate stack {st} on {self.id}')
                stacks.add(st)
                b.by_stack.setdefault(st, []).append(r)
            self.rooms[k] = r
        self.joins = []
        self.avoid = [tuple(p) for p in s.get('separate', [])]
        for k, r in self.rooms.items():
            seen = {k}
            v = r['via']
            while v not in ('walk', 'none'):
                check(v in self.rooms and v not in seen, f'{self.id}.{k} missing or cyclic access path through {v}')
                seen.add(v)
                v = self.rooms[v]['via']
            check(set(r.get('foremost', {}).get('except', [])) <= self.rooms.keys(), f'{k} invalid foremost exception')
            if r['via'] in self.rooms:
                self.joins.append((k, [r['via']], r['min_edge']))
        for j in s.get('adjacent', []):
            self.joins.append((j['room'], j['any_of'], b.edge(j.get('min', b.default_contact))))
        for a, others, d in self.joins+[(a, [c], 0) for a, c in self.avoid]:
            check(a in self.rooms and a not in others and set(others) <= self.rooms.keys(), f'{self.id} bad relation {a} / {others}')
            if d and len(others) == 1:
                check({a, others[0]} not in [set(pair) for pair in self.avoid], f'Contradictory adjacency and separation {a} / {others[0]}')

    def fits(self, k, a):
        return (inside(a, self.rooms[k]['bounds'] if k in self.rooms else self.zone)
                and not any(overlaps(a, q) for q in self.keep))

    def preflight(self):
        pinned = {}
        minimum = self.lo*self.tile**2
        counted = minimum if 'walk' in self.b.count else 0
        for k, r in self.rooms.items():
            r['options'] = [(w, h) for w, h in r['options'] if w <= r['bounds'][2] and h <= r['bounds'][3]
                          and (r['pin'] is None or self.fits(k, (*r['pin'], w, h)))]
            check(r['options'], f'{self.id}.{k} cannot fit its zone or fixed location')
            a = min(w*h for w, h in r['options'])
            minimum += a
            if r['kind'] in self.b.count:
                counted += a
            if r['pin'] is not None and len(r['options']) == 1:
                rect = (*r['pin'], *r['options'][0])
                for other, q in pinned.items():
                    check(not overlaps(rect, q), f'Fixed rooms {k} and {other} overlap')
                pinned[k] = rect
        check(minimum <= self.zone[2]*self.zone[3], f'{self.id} minimum footprint exceeds level envelope')
        for k, a in pinned.items():
            r = self.rooms[k]
            for name, q in pinned.items():
                if k == name:
                    continue
                check(blocked(a, q) not in r.get('clear', []), f'{name} blocks required clear side of {k}')
                f = r.get('foremost')
                if f and name not in f.get('except', []):
                    check(front(a, f['side']) < front(q, f['side']), f'{k} must lead {name} on {f["side"]}')
        for k, others, d in self.joins:
            if k in pinned and all(n in pinned for n in others):
                check(any(contact(pinned[k], pinned[n]) >= d for n in others), f'Fixed {k} cannot reach {others}')
        for k, j in self.avoid:
            if k in pinned and j in pinned:
                check(not contact(pinned[k], pinned[j]), f'Fixed {k} and {j} must be separated')
        self.minimum = self.b.area(counted)
        check(self.minimum <= self.spec.get('max_area', math.inf)+1e-8, f'{self.id} minimum {self.minimum:g} exceeds level cap')
        if self.fixed_tiles:
            validate_tiles(self, self.fixed_tiles)
            for k, a in pinned.items():
                check(not any(overlaps(a, t) for t in self.fixed_tiles), f'{k} overlaps fixed walkway')


def validate_tiles(l, tiles):
    check(l.lo <= len(tiles) <= l.hi, f'{l.id} walkway count outside {l.lo}–{l.hi}')
    if not tiles:
        return
    check(not l.fixed_tiles or sorted(tiles) == sorted(l.fixed_tiles), f'{l.id} fixed walkway changed')
    for i, t in enumerate(tiles):
        check(t[2:] == (l.tile, l.tile) and l.fits('walk', t), f'{l.id} W{i+1} outside buildable area')
        check(not any(overlaps(t, q) for q in tiles[:i]), f'{l.id} W{i+1} overlaps another tile')
    seen = {tiles[0]}
    todo = [tiles[0]]
    while todo:
        a = todo.pop()
        for t in tiles:
            if t not in seen and contact(a, t) == l.tile:
                seen.add(t)
                todo.append(t)
    check(len(seen) == len(tiles), f'{l.id} disconnected walkway tiles')

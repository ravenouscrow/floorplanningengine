"""Extrude audited room unions into a canvas scene and indexed glTF 2.0 binary."""
from collections import defaultdict
import json
import struct
from audit import edges, groups
from brief import check, physical

COLORS = {'main': '#e5daca', 'upper': '#fffefa', 'garage': '#c1a685', 'outdoor': '#9bbfad', 'floor': '#998d7c'}


def contours(shape):
    """Cancel interior seams. At a point contact turn left to keep solids distinct."""
    outgoing = defaultdict(set)
    for a, c in edges(shape):
        outgoing[a].add(c)
    loops = []
    while outgoing:
        start = min(outgoing, key=lambda p:(p[1], p[0]))
        points = [start]
        while True:
            a = points[-1]
            if len(points) > 1:
                dx, dy = a[0]-points[-2][0], a[1]-points[-2][1]
                left = (a[0]-dy, a[1]+dx)
            else:
                left = None
            options = outgoing[a]
            c = left if left in options else min(options)
            options.remove(c)
            if not options:
                del outgoing[a]
            if c == start:
                break
            points.append(c)
        simple = [a for p, a, q in zip(points[-1:]+points[:-1], points, points[1:]+points[:1])
                if (a[0]-p[0])*(q[1]-a[1]) != (a[1]-p[1])*(q[0]-a[0])]
        loops.append(simple)
    signed = sum(x*v-y*u for loop in loops for (x, y), (u, v) in zip(loop, loop[1:]+loop[:1]))
    check(signed == 2*len(shape), 'Contour area mismatch')
    return loops


def build(b, layout):
    volumes = []
    geometries = []
    stories = []
    z = 0
    total = 0

    def add(label, kind, cells, base, top, i):
        loops = contours(cells)
        volumes.append(dict(label=label, kind=kind, story=i, base=base, top=top, area=b.area(len(cells)),
                            loops=[[b.measure(p) for p in loop] for loop in loops]))
        geometries.append((cells, loops))
    for i, s in enumerate(b.stories):
        k = s['source']
        level = b.levels[k]
        title = s.get('label', level.spec.get('label', k))
        shapes = groups(level, *layout[k], s.get('exclude', []))
        footprint = set.union(*shapes.values())
        enclosed = b.area(len(shapes['main'])+len(shapes['garage']))
        total += enclosed
        if s.get('floor', 0):
            new_z = physical(z+s['floor'])
            add('Floor system', 'floor', footprint, z, new_z, i)
            z = new_z
        top = physical(z+s['height'])
        for kind, pts in shapes.items():
            if not pts:
                continue
            style = 'upper' if kind == 'main' and i else kind
            label = title if kind == 'main' else {'garage': 'Garage', 'outdoor': 'Outdoor envelope'}[kind]
            add(label, style, pts, z, top, i)
        stories.append(dict(label=title, source=k, base=z, top=top, enclosed=enclosed, footprint=b.area(len(footprint))))
        z = top
    scene = dict(stories=stories, volumes=volumes, height=z, enclosed=physical(total))
    return scene, glb(b, volumes, geometries)


def quads(shape, loops, z, t, g):
    """Use common x/y cuts so caps and walls share edges, even at reentrant corners."""
    xs = sorted({x for loop in loops for x, y in loop})
    ys = sorted({y for loop in loops for x, y in loop})
    for x, u in zip(xs, xs[1:]):
        for y, v in zip(ys, ys[1:]):
            if (x, y) not in shape:
                continue
            xy = [(x*g, y*g), (u*g, y*g), (u*g, v*g), (x*g, v*g)]
            yield [(i, j, t) for i, j in xy]
            yield [(i, j, z) for i, j in reversed(xy)]
            for k, q in enumerate(((x, y-1), (u, y), (x, v), (x-1, y))):
                if q not in shape:
                    a, c = xy[k], xy[(k+1)%4]
                    yield [(*a, z), (*c, z), (*c, t), (*a, t)]


def glb(b, volumes, geometries):
    """East, up, south in metres. Flat normals follow from glTF face winding."""
    data = bytearray()
    spec = dict(asset=dict(version='2.0', generator='Floor Planning Engine'), scene=0,
              scenes=[dict(nodes=[])], nodes=[], meshes=[], materials=[], bufferViews=[], accessors=[])

    def accessor(values, idx=False):
        n = len(spec['bufferViews'])
        offset = len(data)
        data.extend(struct.pack('<'+str(len(values)) + ('I' if idx else 'f'), *values))
        spec['bufferViews'].append(dict(buffer=0, byteOffset=offset, byteLength=len(data)-offset,
                                         target=34963 if idx else 34962))
        entry = dict(bufferView=n, componentType=5125 if idx else 5126,
                   count=len(values) if idx else len(values)//3, type='SCALAR' if idx else 'VEC3')
        if not idx:
            coords = struct.unpack_from('<'+str(len(values))+'f', data, offset)
            for name, op in [('min', min), ('max', max)]:
                entry[name] = [op(coords[i::3]) for i in range(3)]
        spec['accessors'].append(entry)
        return n
    scale = .3048 if b.units == 'ft' else 1
    for i, (vol, (shape, loops)) in enumerate(zip(volumes, geometries)):
        verts = {}
        idx = []
        for quad in quads(shape, loops, vol['base'], vol['top'], b.g):
            a, c, d, e = [verts.setdefault(p, len(verts)) for p in quad]
            idx.extend([a, c, d, a, d, e])
        coords = [v*scale for x, y, z in verts for v in (x, z, -y)]
        primitive = dict(attributes=dict(POSITION=accessor(coords)), indices=accessor(idx, True), material=i)
        rgb = [(n/255)**2.2 for n in bytes.fromhex(COLORS[vol['kind']][1:])]
        spec['materials'].append(dict(name=vol['kind'], pbrMetallicRoughness=dict(
            baseColorFactor=rgb+[1], metallicFactor=0, roughnessFactor=.85)))
        spec['meshes'].append(dict(name=vol['label'], primitives=[primitive]))
        spec['nodes'].append(dict(name=vol['label'], mesh=i))
        spec['scenes'][0]['nodes'].append(i)
    spec['buffers'] = [dict(byteLength=len(data))]
    info = json.dumps(spec, separators=(',', ':')).encode()
    info += b' '*(-len(info)%4)
    return (struct.pack('<4sIII4s', b'glTF', 2, 28+len(info)+len(data), len(info), b'JSON')+
            info+struct.pack('<I4s', len(data), b'BIN\0')+data)

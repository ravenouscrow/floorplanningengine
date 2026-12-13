"""Produce self-contained SVG room plans, accessible schedules and offline HTML."""
from html import escape
from textwrap import wrap
from base64 import b64encode
import json
from brief import ROOT, contact
from audit import groups
from massing import contours

FILLS = ['#dcebe0', '#efe6d5', '#dde8ef', '#f1dede', '#e7e6d7', '#dfe9e9', '#eee5d8', '#dae2db']


def num(n):
    return f'{n:,.6f}'.rstrip('0').rstrip('.')


def svg(b, l, layout, code):
    p, tiles = layout
    w, h = b.size
    scale = min(720/w, 728/h)
    width, height = w*scale, h*scale

    def pt(x, y):
        return f'{x*scale:.3f},{(h-y)*scale:.3f}'

    def box(rect, attr):
        x, y, r, t = rect
        return f'<rect x="{x*scale:.3f}" y="{(h-y-t)*scale:.3f}" width="{r*scale:.3f}" height="{t*scale:.3f}" {attr}/>'

    def label(x, y, s, size=14, weight=400, fill='#284339', anchor='middle'):
        return (f'<text x="{x:.3f}" y="{y:.3f}" text-anchor="{anchor}" font-size="{size:.2f}" '
                f'font-weight="{weight}" fill="{fill}">{escape(str(s))}</text>')

    def path(loop):
        return 'M'+' L'.join(pt(*a) for a in loop)+'Z'

    def line(a, c, color, pen=1, dash=''):
        return f'<path d="M{pt(*a)} L{pt(*c)}" stroke="{color}" stroke-width="{pen}" stroke-dasharray="{dash or "none"}"/>'
    key = 'g'+code+'_'+l.id
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-58 -53 {width+110:.3f} {height+116:.3f}" '
         f'width="{width+110:.3f}" height="{height+116:.3f}" role="img" font-family="Arial, sans-serif">',
         '<title>'+escape(b.raw['title']+' · '+code+' · '+l.spec.get('label', l.id))+'</title>',
         f'<defs><pattern id="{key}" width="{scale}" height="{scale}" patternUnits="userSpaceOnUse">'
         f'<path d="M0 {scale}V0H{scale}" fill="none" stroke="#748f83" stroke-width=".85" opacity=".50"/></pattern>'
         f'<pattern id="h{key}" width="9" height="9" patternUnits="userSpaceOnUse">'
         '<path d="M0 9L9 0" stroke="#bc8f83" opacity=".6"/></pattern></defs>',
         box(b.box, 'fill="#efece7"'), box(l.zone, 'fill="#fffefa"')]
    for q in l.keep:
        out.append(box(q, f'fill="url(#h{key})" stroke="#b58478"'))
    text = []
    for i, (k, r) in enumerate(l.rooms.items()):
        a = p[k]
        x, y, rw, rh = a
        color = {'garage': '#e3e4e0', 'outdoor': '#e3edd6'}.get(r['kind'], FILLS[i%len(FILLS)])
        out.append(box(a, f'fill="{color}" stroke="#69756c" stroke-width="1.2"'))
        cx, cy = (x+rw/2)*scale, (h-y-rh/2)*scale
        name = r.get('label', k)
        lines = wrap(name, width=max(6, int(rw*scale/11)), break_long_words=False)
        if len(lines) > 3:
            lines = [k]
        dim = ' × '.join(num(b.length(f)) for f in (rw, rh))
        size = min(20, (rw*scale*.88)/(.62*max([len(t) for t in lines]+[len(dim)*.8])),
                 rh*scale*.78/(len(lines)+1.2))
        if size < 8:
            lines = [k]
            size = min(15, rw*scale/(.72*len(k)), rh*scale*.43)
        y0 = cy-(len(lines)-1)*size*.57-size*.22
        for j, s in enumerate(lines):
            text.append(label(cx, y0+j*size*1.14, s, size, 600))
        text.append(label(cx, y0+len(lines)*size*1.1, dim, min(size*.79, rw*scale/(.68*len(dim)))))
    for i, a in enumerate(tiles):
        x, y, t, _ = a
        out.append(box(a, 'fill="#aed8cb" stroke="#567c70" stroke-width="1"'))
        text.append(label((x+t/2)*scale, (h-y-t/2)*scale+4, f'W{i+1}', min(16, t*scale*.30), 700))
    out.append(box(b.box, f'fill="url(#{key})"'))
    group = groups(l, p, tiles)
    for loop in contours(group['main'] | group['garage']):
        out.append(f'<path d="{path(loop)}" fill="none" stroke="#225c49" stroke-width="3.5" stroke-linejoin="round"/>')
    for spec in l.spec.get('adjacent', []):
        a = p[spec['room']]
        x, y, r, t = a
        for k in spec['any_of']:
            u, v, s, m = p[k]
            if contact(a, p[k]) < b.edge(spec.get('min', b.default_contact)):
                continue
            if x+r == u or x == u+s:
                ends = (max(x, u), max(y, v)), (max(x, u), min(y+t, v+m))
            else:
                ends = (max(x, u), max(y, v)), (min(x+r, u+s), max(y, v))
            out.append(line(*ends, '#b85f2e', 3, '7 4'))
    out.extend(text)
    out.append(box(b.box, 'stroke="#a66652" stroke-width="1.5" fill="none"'))
    step = max(1, round(max(w, h)/11))
    for n in (w, h):
        values = [i for i in range(0, n, step) if (n-i)*scale > 26]+[n]
        if n == w:
            for i in values:
                out.append(label(i*scale, height+23, num(b.length(i)), 14))
        if n == h:
            for j in values:
                out.append(label(-11, (h-j)*scale+5, num(b.length(j)), 14, anchor='end'))
        if w == h:
            break
    font = min(16, width/18)
    out.extend([label(0, -21, f'OPTION {code}   /   {l.id.upper()}', min(font, width/(.9*(13+len(code)+len(l.id)))), 700, anchor='start'),
                label(width, -21, 'N ↑', font, 700, anchor='end'),
                label(0, height+49, f'{num(b.g)} {b.units} grid    /    southwest origin', min(14, width/22), anchor='start'),
                '</svg>'])
    return ''.join(out)


def html(b, options):
    base = (ROOT/'assets/viewer.html').read_text(encoding='utf8')
    payload = dict(title=b.raw['title'], site=b.raw['site'], grid=b.g, units=b.units, options=options)
    safe = json.dumps(payload, separators=(',', ':'), ensure_ascii=True).replace('<', '\\u003c')
    return base.replace('GEOMETRYDATA', safe)


def view_option(b, code, title, layout, report, scene, binary, svgs):
    sheets = []
    for key, l in b.levels.items():
        p, tiles = layout[key]
        a = report['levels'][key]
        rows = []
        for k, r in l.rooms.items():
            dims = b.measure(p[k])
            access = a['access'][k]
            rows.append([r.get('label', k), ', '.join(map(num, dims[:2])), ' × '.join(map(num, dims[2:])),
                         ', '.join(access) or '—', ' '.join(a['clear_sides'][k]) or '—'])
        sheets.append(dict(label=l.spec.get('label', key), svg=svgs[key], rows=rows,
                       tiles=[', '.join(map(num, b.measure(t[:2]))) for t in tiles], audit=a,
                       path=f'{code}-{key}.svg'))
    return dict(code=code, title=title, sheets=sheets, model=scene, glb=b64encode(binary).decode('ascii'),
                score=report['score'], counted=report['counted'], delta=report['target_delta'])

"""Render fixed-layout SVG documentation diagrams with the Python standard library.

Run: python docs/diagrams/render.py
Explicit coordinates keep feedback arrows from reordering nodes across renderers.
"""
from pathlib import Path
import xml.etree.ElementTree as ET

NS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', NS)
OUT = Path(__file__).resolve().parent
INK = '#475569'
BLUE = '#2563a6'


def element(parent, name, **attributes):
    return ET.SubElement(parent, f'{{{NS}}}{name}', {k.replace('_', '-'): str(v) for k, v in attributes.items()})


def canvas(width, height, title, description, background=True):
    svg = ET.Element(f'{{{NS}}}svg', {'viewBox': f'0 0 {width} {height}',
        'width': str(width), 'height': str(height), 'role': 'img', 'aria-labelledby': 'title description'})
    element(svg, 'title', id='title').text = title
    element(svg, 'desc', id='description').text = description
    if background:
        element(svg, 'rect', width=width, height=height, fill='#ffffff', rx=8)
    defs = element(svg, 'defs')
    for name, color in [('arrow', INK), ('restart', BLUE)]:
        marker = element(defs, 'marker', id=name, viewBox='0 0 10 10', refX=9, refY=5,
                         markerWidth=10, markerHeight=10, markerUnits='userSpaceOnUse', orient='auto')
        element(marker, 'path', d='M 0 0 L 10 5 L 0 10 z', fill=color)
    return svg


def text(svg, x, y, lines, size=20, color='#152536', background=None):
    if isinstance(lines, str):
        lines = [lines]
    if background:
        width = max(map(len, lines))*size*0.6+16
        height = len(lines)*size*1.24+8
        element(svg, 'rect', x=x-width/2, y=y-height/2, width=width, height=height, fill=background)
    node = element(svg, 'text', x=x, y=y, fill=color, font_family='Arial, Helvetica, sans-serif',
                   font_size=size, text_anchor='middle', dominant_baseline='middle')
    first = y - (len(lines)-1)*size*0.62
    for index, line in enumerate(lines):
        element(node, 'tspan', x=x, y=first+index*size*1.24).text = line


def node(svg, x, y, width, height, label):
    element(svg, 'rect', x=x, y=y, width=width, height=height, rx=6,
            fill='#edf5ff', stroke='#32658a', stroke_width=2)
    text(svg, x+width/2, y+height/2, label, size=22)


def arrow(svg, points, dashed=False):
    attributes = dict(points=' '.join(f'{x},{y}' for x, y in points), fill='none',
                      stroke=BLUE if dashed else INK, stroke_width=2,
                      stroke_linejoin='round', stroke_linecap='round',
                      marker_end='url(#restart)' if dashed else 'url(#arrow)')
    if dashed:
        attributes['stroke_dasharray'] = '7 6'
    element(svg, 'polyline', **attributes)


def save(svg, name):
    name = f"{Path(name).stem}-{svg.get('width')}x{svg.get('height')}.svg"
    ET.indent(svg, space='  ')
    ET.ElementTree(svg).write(OUT/name, encoding='utf-8', xml_declaration=True)


def workflow():
    svg = canvas(760, 800, 'Starting graph workflow',
        'host:Bootstrap in the System graph enters q:Orient in the Process graph, followed by q:Act, q:Reflect, q:Preserve, and q:Finish. '
        'Reflect chooses another Act or Preserve; Preserve can return to Act or finish. A dashed Host restart returns Finish to host:Bootstrap in fresh context.',
        background=False)
    element(svg, 'rect', x=110, y=280, width=340, height=370, rx=8,
            fill='#f8fafc', stroke='#cbd5e1', stroke_width=2)
    arrow(svg, [(300,104),(300,170)])
    arrow(svg, [(300,234),(300,340)])
    arrow(svg, [(300,404),(300,450)])
    arrow(svg, [(190,482),(145,482),(145,372),(190,372)])
    arrow(svg, [(410,592),(435,592),(435,372),(410,372)])
    arrow(svg, [(300,514),(300,560)])
    arrow(svg, [(300,624),(300,690)])
    arrow(svg, [(410,722),(535,722),(535,72),(410,72)], dashed=True)
    text(svg, 280, 310, 'Tool use and graph revision', size=19, background='#f8fafc')
    for label, y in [('host:Bootstrap',40),('q:Orient',170),('q:Act',340),('q:Reflect',450),('q:Preserve',560),('q:Finish',690)]:
        node(svg,190,y,220,64,label)
    text(svg,300,138,'Process entry',size=17,background='#ffffff')
    text(svg,210,427,'More work',size=18)
    text(svg,300,660,'Ready to finish',size=19,background='#ffffff')
    text(svg,645,388,['New cycle', 'fresh context'],size=20,color=BLUE)
    svg.set('viewBox', '100 30 630 735')
    svg.set('width', '720')
    svg.set('height', '840')
    save(svg,'workflow-single-bootstrap.svg')


def runtime():
    svg = canvas(780, 800, 'Runtime execution cycle',
        'Load the saved graph. The model calls tools, inspects results, and saves revisions. '
        'finish_cycle either stops the run or starts another cycle with fresh context.')
    arrow(svg, [(380,94),(380,180)])
    arrow(svg, [(245,212),(135,212),(135,330)])
    arrow(svg, [(250,368),(275,368),(275,244)])
    arrow(svg, [(515,212),(625,212),(625,330)])
    arrow(svg, [(510,368),(485,368),(485,244)])
    arrow(svg, [(380,244),(380,480)])
    arrow(svg, [(380,544),(380,610)])
    arrow(svg, [(515,512),(750,512),(750,62),(515,62)], dashed=True)
    node(svg,245,30,270,64,'Load saved graph')
    node(svg,245,180,270,64,['Model interprets', 'the graph'])
    node(svg,20,330,230,76,['Call tools and', 'inspect results'])
    node(svg,510,330,230,76,['Save graph', 'revisions'])
    node(svg,245,480,270,64,'finish_cycle')
    node(svg,245,610,270,64,'End the run')
    text(svg,380,578,'Stop',size=19,background='#ffffff')
    text(svg,635,130,['Continue:', 'fresh context'],size=19,color=BLUE)
    text(svg,390,742,[
        'The dashed arrow shows the Host starting a new cycle',
        'when continuation is requested and limits permit.',
        'It is not a relationship in the graph.',
    ],size=18)
    save(svg,'runtime-graph-entry.svg')


if __name__ == '__main__':
    workflow()
    runtime()

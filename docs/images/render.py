"""Render fixed-layout SVG documentation diagrams with the Python standard library.

Run: python docs/images/render.py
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


def frame(svg, bounds):
    """Add a padded outer frame inside the SVG so every renderer sees it."""
    x, y, width, height = bounds
    padding = 20
    x, y = x-padding, y-padding
    width, height = width+2*padding, height+2*padding
    svg.set('viewBox', f'{x} {y} {width} {height}')
    # Preserve proportions and use an even height for half-size README previews.
    svg.set('height', str(2*round(float(svg.get('width'))*height/width/2)))
    background = element(svg, 'rect', x=x, y=y, width=width, height=height, fill='#ffffff')
    svg.remove(background)
    svg.insert(2, background)
    border = element(svg, 'rect', x=x+2, y=y+2, width=width-4, height=height-4,
                     rx=12, fill='none', stroke='#cbd5e1', stroke_width=2)
    svg.remove(border)
    svg.insert(3, border)


def save(svg, name):
    name = f"{Path(name).stem}-{svg.get('width')}x{svg.get('height')}.svg"
    ET.indent(svg, space='  ')
    ET.ElementTree(svg).write(OUT/name, encoding='utf-8', xml_declaration=True)


def workflow():
    svg = canvas(760, 800, 'Starting graph workflow',
        'host:Bootstrap in the System graph enters q:Orient in the Process graph, followed by q:Act, q:Reflect, q:Preserve, and q:Finish. '
        'Reflect chooses another Act or Preserve; Preserve can return to Act or finish. Successful saves and requested continuation restart through the Host in fresh context.',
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
    arrow(svg, [(190,202),(85,202),(85,722),(190,722)])
    arrow(svg, [(410,372),(495,372),(495,72),(410,72)], dashed=True)
    arrow(svg, [(410,722),(550,722),(550,72),(410,72)], dashed=True)
    text(svg, 280, 310, 'Tool use and graph revision', size=19, background='#f8fafc')
    for label, y in [('host:Bootstrap',40),('q:Orient',170),('q:Act',340),('q:Reflect',450),('q:Preserve',560),('q:Finish',690)]:
        node(svg,190,y,220,64,label)
    text(svg,300,138,'Process entry',size=17,background='#ffffff')
    text(svg,210,427,'More work',size=18)
    text(svg,300,660,'Ready to finish',size=19,background='#ffffff')
    text(svg,635,315,['Successful save', 'fresh context'],size=18,color=BLUE)
    text(svg,635,650,['Continue', 'fresh context'],size=18,color=BLUE)
    text(svg,85,165,['Work', 'complete'],size=17)

    frame(svg, (60, 30, 670, 735))
    save(svg,'workflow-commit-boundary.svg')


def system_instructions():
    svg = canvas(560, 470, 'System instructions and Process entry',
        'Operator-controlled System instructions contain bootstrap.md followed by '
        'system.ttl. Bootstrap instructions enter the System graph at host:Bootstrap, '
        'which follows q:Process q:entryPoint into the editable Process graph. '
        'The initial target is q:Orient.', background=False)
    element(svg, 'rect', x=30, y=10, width=500, height=285, rx=12,
            fill='#f2f6fc', stroke='#cbd5e1', stroke_width=2)
    text(svg, 280, 39, 'System instructions', size=27, color=BLUE)
    text(svg, 280, 69, 'Operator-controlled', size=21, color=INK)

    for y, label in [(95, ['Bootstrap instructions', 'bootstrap.md']),
                     (205, ['System graph · system.ttl', 'host:Bootstrap'])]:
        element(svg, 'rect', x=65, y=y, width=430, height=70, rx=6,
                fill='#edf5ff', stroke='#32658a', stroke_width=2)
        text(svg, 280, y+35, label, size=26)
    arrow(svg, [(280,165),(280,205)])

    # Entry crosses into the editable graph; it is not part of system instructions.
    arrow(svg, [(280,275),(280,340)])
    element(svg, 'rect', x=30, y=340, width=500, height=90, rx=12,
            fill='#e6f5f2', stroke='#197b79', stroke_width=2)
    text(svg, 280, 385, ['Process entry point', 'q:Orient (initial target)'],
         size=26, color='#145e5c')
    text(svg, 280, 451, 'Model-editable', size=21, color=INK)
    frame(svg, (20, 0, 520, 470))
    save(svg, 'system-instructions-white-framed.svg')


def runtime():
    svg = canvas(1040, 1000, 'Host and Model execution cycle',
        'The Host builds fresh context from the saved Process graph, system instructions, '
        'and tools. The Model interprets the graph and exchanges tool calls and results '
        'with the Host. A successful update_state saves a revision and ends the cycle. finish_cycle asks the Host to stop '
        'or continue when limits permit. A dashed return starts a fresh cycle.')
    host_fill, model_fill = '#f2f6fc', '#f7f4fc'
    violet, teal = '#7257a3', '#197b79'

    def label(x, y, value, size=20, color='#152536', bold=False):
        text(svg, x, y, value, size=size, color=color)
        if bold:
            svg[-1].set('font-weight', '600')

    def card(x, y, width, height, title, subtitle, stroke, fill='#ffffff'):
        element(svg, 'rect', x=x, y=y, width=width, height=height, rx=13,
                fill=fill, stroke=stroke, stroke_width=1.5)
        label(x+width/2, y+height*0.34, title, size=21, bold=True)
        label(x+width/2, y+height*0.70, subtitle, size=15, color=INK)

    label(520, 35, 'EXECUTION CYCLE', size=14, color=BLUE, bold=True)
    label(520, 75, 'Fresh context. Persistent graph.', size=29, bold=True)
    for x, fill, color, title in [(60, host_fill, BLUE, 'Host'),
                                   (560, model_fill, violet, 'Model')]:
        element(svg, 'rect', x=x, y=122, width=420, height=742, rx=18,
                fill=fill, stroke='#dce3ed', stroke_width=1)
        label(x+210, 153, title, size=24, color=color, bold=True)
        element(svg, 'line', x1=x+20, y1=174, x2=x+400, y2=174,
                stroke='#dce3ed', stroke_width=1)

    # Context crosses to the model. Tool requests and results have separate paths.
    arrow(svg, [(440,236),(770,236),(770,285)])
    arrow(svg, [(600,315),(440,315)])
    arrow(svg, [(440,375),(600,375)])
    # update_state is one possible effect of a tool request, not every action.
    arrow(svg, [(275,403),(275,495)])
    arrow(svg, [(400,550),(460,550),(460,705),(425,705)])
    arrow(svg, [(770,403),(770,515)])
    arrow(svg, [(610,554),(520,554),(520,705),(425,705)])
    arrow(svg, [(275,765),(275,805)])
    # Only the Host can restart the API context; this is not a Process graph edge.
    arrow(svg, [(125,705),(32,705),(32,183),(275,183),(275,195)], dashed=True)

    card(110,195,330,82,'Build fresh context',
         'Graph + receipt + instructions + tools', BLUE)
    card(110,285,330,118,'Handle tool request',
         ['Worker tools · human input', 'or self-authored prompts'], BLUE)
    card(600,285,340,118,'Interpret Process graph',
         'Choose the next action', violet)
    card(610,515,330,78,'finish_cycle',
         'Request continuation or stop', violet)

    # A flat card keeps retained data visually distinct without a 3-D symbol.
    element(svg, 'rect', x=150, y=495, width=250, height=104, rx=13,
            fill='#e6f5f2', stroke=teal, stroke_width=1.6)
    label(275,555,['Saved','Process graph'],size=20,color='#145e5c',bold=True)
    label(275,616,'Model-editable · worker-owned',size=14,color=INK)

    element(svg, 'polygon', points='275,645 425,705 275,765 125,705',
            fill='#ffffff', stroke=BLUE, stroke_width=1.5)
    label(275,705,['Continue requested','and limits permit?'],size=17,bold=True)
    element(svg, 'rect', x=195, y=805, width=160, height=40, rx=20,
            fill='#25364f')
    label(275,825,'Stop run',size=18,color='#ffffff',bold=True)

    label(525,216,'Fresh context',size=15,color=INK)
    label(520,299,'Tool call',size=15,color=violet)
    label(520,357,'Other results',size=15,color=teal)
    label(350,450,'update_state',size=16,color=teal)
    label(410,630,'Save ends cycle',size=14,color=INK)
    label(855,459,'When ready',size=15,color=INK)
    label(85,732,'Continue',size=14,color=BLUE)
    label(315,785,'Stop',size=14,color=INK)

    element(svg, 'rect', x=60, y=890, width=920, height=82, rx=12,
            fill='#f6f8fb')
    label(520,920,'The dashed path starts a new Host cycle from the saved graph.',
          size=16,color=INK)
    label(520,947,'It is not a relationship in the Process graph.',size=16,color=INK)
    save(svg,'runtime-commit-boundary.svg')


def graph_exchange_workflow():
    svg = canvas(760, 900, 'Initial editable process and graph exchange',
        'host:Bootstrap enters q:Orient. Orient chooses Reflect for an unassessed result, Act for a new action, or Finish. Reflect can lead to Act or Preserve. Preserve can revise the action or choose Finish. The Host saves the submitted graph and any actual action result before fresh context.', background=False)
    element(svg, 'rect', x=100, y=145, width=620, height=565, rx=12,
            fill='#f8fafc', stroke='#cbd5e1', stroke_width=2)
    text(svg, 500, 172, 'Initial editable Process graph', size=20)
    for label, y in [('host:Bootstrap',25), ('q:Orient',200), ('q:Reflect',330),
                     ('q:Act',460), ('q:Preserve',615)]:
        node(svg, 185, y, 220, 65, label)
    node(svg, 490, 615, 210, 65, 'q:Finish')
    arrow(svg, [(295,90),(295,200)])
    arrow(svg, [(295,265),(295,330)])
    arrow(svg, [(295,395),(295,460)])
    arrow(svg, [(295,525),(295,615)])
    arrow(svg, [(405,232),(440,232),(440,492),(405,492)])
    arrow(svg, [(185,362),(155,362),(155,647),(185,647)])
    arrow(svg, [(405,647),(440,647),(440,492),(405,492)])
    arrow(svg, [(405,647),(490,647)])
    arrow(svg, [(405,232),(595,232),(595,615)])
    text(svg, 295, 295, 'Assess a result', size=17, background='#f8fafc')
    text(svg, 595, 290, ['Work', 'complete'], size=17, background='#f8fafc')
    text(svg, 295, 571, ['Describe one action', 'and retain understanding'], size=18, background='#f8fafc')
    node(svg, 110, 780, 370, 85, ['Host saves graph', 'and any action result'])
    arrow(svg, [(295,680),(295,780)])
    arrow(svg, [(595,680),(595,822),(480,822)])
    text(svg, 295, 741, 'Submit edits + optional body', size=17, background='#ffffff')
    text(svg, 595, 742, 'Stop or wait', size=17, background='#ffffff')
    arrow(svg, [(480,842),(740,842),(740,57),(405,57)], dashed=True)
    text(svg, 615, 875, ['Continue when requested', 'and limits permit'], size=16, color=BLUE)
    save(svg, 'workflow-graph-process.svg')


def graph_exchange_system():
    svg = canvas(560, 610, 'System instructions for graph exchange',
        'Operator-controlled bootstrap instructions, System graph and fixed exchange contract accompany the model-editable Process graph in each fresh context.')
    element(svg, 'rect', x=30, y=20, width=500, height=395, rx=12,
            fill='#f2f6fc', stroke='#cbd5e1', stroke_width=2)
    text(svg, 280, 52, 'System instructions', size=26, color=BLUE)
    text(svg, 280, 83, 'Operator-controlled', size=19, color=INK)
    for y, label in [(115, ['Bootstrap instructions', 'bootstrap.md']),
                     (215, ['System graph', 'system.ttl · host:Bootstrap']),
                     (315, ['Fixed exchange contract', 'exchange.md'])]:
        node(svg, 65, y, 430, 70, label)
    arrow(svg, [(280,185),(280,215)])
    arrow(svg, [(280,285),(280,315)])
    arrow(svg, [(280,415),(280,480)])
    element(svg, 'rect', x=30, y=480, width=500, height=100, rx=12,
            fill='#e6f5f2', stroke='#197b79', stroke_width=2)
    text(svg, 280, 530, ['Process entry point', 'q:Orient (initial target)'], size=24, color='#145e5c')
    save(svg, 'system-graph-exchange.svg')


def submission_example():
    svg = canvas(640, 520, 'A model submission: list the working directory',
        'Graph edits set x:Round to execute a shell action and save its result at '
        'q:DirectoryListing. A boundary separates the edits from the literal ls -la '
        'command body. The x and q prefixes are inherited from the supplied graph.')
    element(svg, 'rect', x=10, y=10, width=620, height=500, rx=12,
            fill='#ffffff', stroke='#cbd5e1', stroke_width=2)
    text(svg, 320, 43, 'A model submission', size=27)

    element(svg, 'rect', x=35, y=106, width=570, height=178, rx=8,
            fill='#f2f6fc', stroke='#cbd5e1', stroke_width=1)
    text(svg, 320, 84, 'Graph edits', size=22, color=BLUE)
    lines = ['Edit: set', 'x:Round x:directive x:execute ;',
             '    x:action "shell" ;', '    x:result q:DirectoryListing .']
    for index, line in enumerate(lines):
        code = element(svg, 'text', x=57, y=142+39*index, fill='#152536',
                       font_family='Consolas, Liberation Mono, monospace', font_size=25)
        code.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
        code.text = line

    boundary = element(svg, 'text', x=57, y=319, fill=INK,
                       font_family='Consolas, Liberation Mono, monospace', font_size=24)
    boundary.text = '---BOOTSTRAP-BODY---'
    text(svg, 320, 352, 'Command body', size=22, color='#197b79')
    element(svg, 'rect', x=35, y=371, width=570, height=59, rx=8,
            fill='#e6f5f2', stroke='#197b79', stroke_width=1)
    command = element(svg, 'text', x=57, y=409, fill='#152536',
                      font_family='Consolas, Liberation Mono, monospace', font_size=26)
    command.text = 'ls -la'
    text(svg, 320, 469, ['The Host saves the edits, runs the command,',
                         'and records its result at q:DirectoryListing.'], size=22)
    save(svg, 'submission-example.svg')


def turtle_transcript_workflow():
    svg = canvas(760, 900, 'Initial Turtle transcript process',
        'System bootstrap enters Orient. Act leads to Review; Review can act again, preserve, or finish. '
        'Preserve can return to Orient or Act, or finish. Explicit consolidation starts a fresh Host cycle.')
    element(svg, 'rect', x=12, y=12, width=736, height=876, rx=12,
            fill='none', stroke='#cbd5e1', stroke_width=2)
    element(svg, 'rect', x=45, y=160, width=630, height=685, rx=10,
            fill='#f8fafc', stroke='#cbd5e1', stroke_width=2)
    # Draw the heading after edges so the entry arrow does not cross its text.
    arrow(svg, [(300,104),(300,200)])
    arrow(svg, [(300,264),(300,320)])
    arrow(svg, [(300,384),(300,440)])
    arrow(svg, [(300,504),(300,560)])
    arrow(svg, [(300,624),(300,760)])
    arrow(svg, [(190,472),(145,472),(145,352),(190,352)])
    arrow(svg, [(410,592),(480,592),(480,352),(410,352)])
    arrow(svg, [(190,592),(95,592),(95,232),(190,232)])
    arrow(svg, [(410,232),(640,232),(640,792),(410,792)])
    arrow(svg, [(410,472),(590,472),(590,792),(410,792)])
    arrow(svg, [(410,592),(710,592),(710,72),(410,72)], dashed=True)
    for label, y in [('host:Bootstrap',40),('q:Orient',200),('q:Act',320),
                     ('q:Review',440),('q:Preserve',560),('q:Finish',760)]:
        node(svg,190,y,220,64,label)
    text(svg,300,177,'Initial editable process',size=20,background='#f8fafc')
    text(svg,300,145,'Process entry',size=17,background='#ffffff')
    element(svg,'rect',x=234,y=398,width=132,height=28,rx=5,
            fill='#ffffff',stroke='#cbd5e1',stroke_width=1)
    text(svg,300,412,'Assess result',size=17)
    element(svg,'rect',x=184,y=658,width=232,height=58,rx=5,
            fill='#ffffff',stroke='#cbd5e1',stroke_width=1)
    text(svg,300,687,['Organize retained work', 'or finish'],size=18)
    text(svg,585,115,['# consolidate', 'Fresh cycle'],size=20,color=BLUE)
    element(svg,'rect',x=533,y=681,width=114,height=58,rx=5,
            fill='#ffffff',stroke='#cbd5e1',stroke_width=1)
    text(svg,590,710,['Finish when', 'ready'],size=17)
    text(svg,380,867,'Procedures and relationships remain model-editable',size=19)
    save(svg, 'workflow-turtle-transcript-labels.svg')


def turtle_transcript_system():
    svg = canvas(560, 610, 'System instructions for Turtle transcript',
        'Operator-controlled Bootstrap comments, System graph and transcript contract accompany the editable Turtle document.')
    element(svg, 'rect', x=30, y=20, width=500, height=395, rx=12,
            fill='#f2f6fc', stroke='#cbd5e1', stroke_width=2)
    text(svg,280,52,'System instructions',size=26,color=BLUE)
    text(svg,280,83,'Operator-controlled',size=19,color=INK)
    for y,label in [(115,['Bootstrap comments','Opening of system.ttl']),
                    (215,['System graph','system.ttl · host:Bootstrap']),
                    (315,['Fixed transcript contract','transcript-contract.ttl'])]:
        node(svg,65,y,430,70,label)
    arrow(svg,[(280,185),(280,215)])
    arrow(svg,[(280,285),(280,315)])
    arrow(svg,[(280,415),(280,480)])
    element(svg,'rect',x=30,y=480,width=500,height=100,rx=12,
            fill='#e6f5f2',stroke='#197b79',stroke_width=2)
    text(svg,280,530,['Editable document','q:Orient (initial entry)'],size=24,color='#145e5c')
    save(svg,'system-turtle-transcript-embedded.svg')


def turtle_transcript_submission():
    svg=canvas(640,520,'A Turtle transcript submission',
        'A finding is added as a Turtle statement. A command comment block carries ls -la. The Host appends the actual result as comments.')
    element(svg,'rect',x=10,y=10,width=620,height=500,rx=12,
            fill='#ffffff',stroke='#cbd5e1',stroke_width=2)
    text(svg,320,43,'A model submission',size=27)
    text(svg,320,88,'Retained graph statements',size=22,color=BLUE)
    element(svg,'rect',x=30,y=110,width=580,height=100,rx=8,
            fill='#f2f6fc',stroke='#cbd5e1',stroke_width=1)
    text(svg,320,245,'Command comment block',size=22,color='#197b79')
    element(svg,'rect',x=30,y=268,width=580,height=140,rx=8,
            fill='#e6f5f2',stroke='#197b79',stroke_width=1)
    lines=[(142,'q:DirectoryReview a q:State ;'),(181,'    q:nextStep "List the files." .'),
           (304,'# command c1 shell boundary=END_C1'),(345,'# ls -la'),(386,'# END_C1')]
    for y,line in lines:
        code=element(svg,'text',x=48,y=y,fill='#152536',
                     font_family='Consolas, Liberation Mono, monospace',font_size=24)
        code.set('{http://www.w3.org/XML/1998/namespace}space','preserve')
        code.text=line
    text(svg,320,457,['The Host appends the actual result.', 'The complete document remains valid Turtle.'],size=22)
    save(svg,'submission-turtle-transcript.svg')


if __name__ == '__main__':
    workflow()
    system_instructions()
    runtime()
    graph_exchange_workflow()
    graph_exchange_system()
    submission_example()
    turtle_transcript_workflow()
    turtle_transcript_system()
    turtle_transcript_submission()

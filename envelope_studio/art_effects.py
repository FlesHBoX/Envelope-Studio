"""Non-destructive appearance settings and conservative SVG paint editing.

Color replacement edits explicit static paint declarations, not geometry or CSS
selector resolution. Tonal modes operate on the final rendered pixels in Qt.
"""
import math
import re
from xml.dom import minidom
from .artwork import validate_svg

DEFAULTS={'mode':'original','brightness':100,'contrast':100,'threshold':128,'opacity':100,
          'colors':{},'fill':None,'stroke':None,'stroke_width':None,'fill_opacity':None,'stroke_opacity':None}
PAINTS={'fill','stroke','color','stop-color','flood-color','lighting-color'}
SHAPES={'path','rect','circle','ellipse','polygon','polyline','line','text','tspan','use'}
HEX=re.compile(r'^#[0-9a-fA-F]{6}$')
TOKEN=re.compile(r'^(?:#[0-9a-fA-F]{3,8}|[a-zA-Z]+|rgba?\([^;{}]+\))$')
SPECIAL={'none','inherit','currentcolor','transparent','initial','unset','revert','context-fill','context-stroke'}
DECL=re.compile(r'(?P<lead>(?:^|[;{])\s*)(?P<key>[\w-]+)(?P<colon>\s*:\s*)(?P<value>[^;}]+)',re.M)

def paint_token(value):
    value=value.strip().lower()
    if value in SPECIAL or not TOKEN.fullmatch(value):return None
    if re.fullmatch(r'#[0-9a-f]{3}',value):value='#'+''.join(c*2 for c in value[1:])
    return value

def normalized(value):
    if not isinstance(value,dict) or set(value)-DEFAULTS.keys():raise ValueError('Invalid artwork appearance.')
    out={**DEFAULTS,**value};out['colors']=dict(out['colors']) if isinstance(out['colors'],dict) else None
    if out['mode'] not in ('original','gray','threshold'):raise ValueError('Invalid artwork mode.')
    for key,lo,hi in [('brightness',0,200),('contrast',0,200),('threshold',0,255),('opacity',0,100),('stroke_width',0,100),('fill_opacity',0,100),('stroke_opacity',0,100)]:
        v=out[key]
        if v is None and key in ('stroke_width','fill_opacity','stroke_opacity'):continue
        if not isinstance(v,(int,float)) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError('Invalid appearance value: '+key)
    for key in ('fill','stroke'):
        v=out[key]
        if v is not None and (not isinstance(v,str) or (v!='none' and not HEX.fullmatch(v))):raise ValueError('Invalid paint override.')
    if out['colors'] is None or len(out['colors'])>512:raise ValueError('Invalid color replacement map.')
    for k,v in out['colors'].items():
        if not isinstance(k,str) or len(k)>100 or paint_token(k)!=k or not isinstance(v,str) or not HEX.fullmatch(v):raise ValueError('Invalid replacement color.')
    return {k:v for k,v in out.items() if v!=DEFAULTS[k]}

def declarations(text,fn):
    def replace(m):
        v=m['value']; important=re.search(r'\s*!important\s*$',v,re.I)
        core=v[:important.start()] if important else v
        new=fn(m['key'].lower(),core)
        return m['lead']+m['key']+m['colon']+new+(important.group() if important else '')
    return DECL.sub(replace,text)

def parse(data):return minidom.parseString(validate_svg(data))

def elements(dom):return dom.getElementsByTagName('*')

def discover_colors(data):
    dom=parse(data); result=set()
    def collect(key,value):
        token=paint_token(value)
        if key in PAINTS and token:result.add(token)
        return value
    for el in elements(dom):
        for key in PAINTS:
            if el.hasAttribute(key):collect(key,el.getAttribute(key))
        if el.hasAttribute('style'):declarations(el.getAttribute('style'),collect)
        if el.localName=='style':
            for n in el.childNodes:
                if n.nodeType in (n.TEXT_NODE,n.CDATA_SECTION_NODE):declarations(n.data,collect)
    return sorted(result)

def svg_with_effects(data,settings):
    settings=normalized(settings); colors=settings.get('colors',{})
    overrides={k.replace('_','-'):str(settings[k]/100 if k.endswith('opacity') else settings[k]) for k in ('fill','stroke','stroke_width','fill_opacity','stroke_opacity') if k in settings}
    if not colors and not overrides:return validate_svg(data)
    dom=parse(data)
    def replace(key,value):return colors.get(paint_token(value),value) if key in PAINTS else value
    for el in elements(dom):
        for key in PAINTS:
            if el.hasAttribute(key):el.setAttribute(key,replace(key,el.getAttribute(key)))
        if el.hasAttribute('style'):el.setAttribute('style',declarations(el.getAttribute('style'),replace))
        if el.localName=='style':
            for n in el.childNodes:
                if n.nodeType in (n.TEXT_NODE,n.CDATA_SECTION_NODE):n.data=declarations(n.data,replace)
        # Don't override clip/mask geometry or definition shapes indiscriminately.
        parent=el.parentNode; excluded=False
        while parent and parent.nodeType==parent.ELEMENT_NODE:
            if parent.localName in ('clipPath','mask','pattern','marker'):excluded=True;break
            parent=parent.parentNode
        if overrides and el.localName in SHAPES and not excluded:
            style=el.getAttribute('style').rstrip(' ;')
            el.setAttribute('style',style+';'+';'.join(k+':'+v for k,v in overrides.items()) if style else ';'.join(k+':'+v for k,v in overrides.items()))
    return validate_svg(dom.toxml(encoding='utf-8'))

def needs_raster(settings):return settings.get('mode','original')!='original' or settings.get('brightness',100)!=100 or settings.get('contrast',100)!=100

def tone_lut(settings):
    b=settings.get('brightness',100)/100;c=settings.get('contrast',100)/100
    values=[min(255,max(0,round((v*b-127.5)*c+127.5))) for v in range(256)]
    if settings.get('mode')=='threshold':values=[255 if v>=settings.get('threshold',128) else 0 for v in values]
    return bytes(values)

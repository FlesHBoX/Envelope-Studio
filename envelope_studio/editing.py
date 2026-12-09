"""Pure document snapshots, clipboard encoding and handle geometry."""
import base64
import copy
import json
import math
from dataclasses import asdict
from .model import Document, Item, MAX_ASSET

MIME = 'application/x-envelopestudio-object+json'

def snapshot(doc):
    # Immutable asset bytes are shared, not copied into every history entry.
    return Document(doc.width, doc.height, copy.deepcopy(doc.items),
                    dict(doc.assets), copy.deepcopy(doc.metadata))

def clipboard_encode(doc, item):
    row=asdict(item); row.pop('group',None)
    if not item.appearance:row.pop('appearance',None)
    result = {'version': 1, 'item': row}
    if item.kind == 'art':
        result['data'] = base64.b64encode(doc.assets[item.asset]).decode('ascii')
        result['meta'] = doc.metadata.get(item.asset, {})
    return json.dumps(result).encode('utf-8')

def clipboard_decode(data, doc):
    from pathlib import Path
    import uuid
    if len(data) > MAX_ASSET * 2: raise ValueError('Clipboard object is too large.')
    payload = json.loads(data)
    if payload.get('version') != 1: raise ValueError('Unsupported clipboard format.')
    item = Item(**payload['item'])
    from .art_effects import normalized
    item.appearance=normalized(item.appearance)
    if item.kind not in ('art', 'text') or not all(isinstance(v, (int,float)) and math.isfinite(v) and abs(v) <= 100000 for v in (item.x,item.y,item.w,item.h,item.rotation,item.font_size)) or min(item.w,item.h,item.font_size)<=0:
        raise ValueError('Invalid clipboard object.')
    if item.kind == 'art':
        raw = base64.b64decode(payload['data'], validate=True)
        suffix = Path(item.asset).suffix.lower()
        if suffix == '.svg':
            from .artwork import validate_svg
            raw = validate_svg(raw)
        item.asset = doc.add_asset(raw, suffix, payload.get('meta', {}))
    item.id = uuid.uuid4().hex
    item.locked = False
    item.group = ''
    return item

def rotate(x,y,degrees):
    a=math.radians(degrees); c,s=math.cos(a),math.sin(a)
    return c*x-s*y,s*x+c*y

def local_to_world(item,x,y):
    dx,dy=rotate((x-item.w/2)*(-1 if item.flip_x else 1), (y-item.h/2)*(-1 if item.flip_y else 1), item.rotation)
    return item.x+item.w/2+dx,item.y+item.h/2+dy

def resized(item, corner, world, keep=False, minimum=2.16):
    """Resize about opposite corner in scene coordinates, preserving rotation/flips."""
    sx,sy=corner
    anchor=local_to_world(item,0 if sx>0 else item.w,0 if sy>0 else item.h)
    dx,dy=rotate(world[0]-anchor[0],world[1]-anchor[1],-item.rotation)
    fx,fy=(-1 if item.flip_x else 1),(-1 if item.flip_y else 1)
    w,h=dx*sx*fx,dy*sy*fy
    if keep:
        scale=max(minimum/item.w,minimum/item.h,(w*item.w+h*item.h)/(item.w**2+item.h**2))
        w,h=item.w*scale,item.h*scale
    else:w,h=max(minimum,w),max(minimum,h)
    cx,cy=rotate(sx*fx*w/2,sy*fy*h/2,item.rotation)
    return anchor[0]+cx-w/2,anchor[1]+cy-h/2,w,h

def rotation_delta(center,start,end):
    a=math.atan2(start[1]-center[1],start[0]-center[0]); b=math.atan2(end[1]-center[1],end[0]-center[0])
    return (math.degrees(b-a)+180)%360-180

def resize_cursor_index(dx,dy):
    """Nearest of four screen-space resize directions (modulo 180°)."""
    return int(math.floor((math.degrees(math.atan2(dy,dx))%180+22.5)/45))%4

def paste_position(item,items,width,height,step=7.2):
    """Keep source coordinates unless another object already starts there.

    Try a small diagonal cascade in the page, then search the page for a
    vacant position. Do not change the source object's size or rotation.
    """
    occupied=[(i.x,i.y) for i in items]
    def free(x,y):return all(abs(x-a)>.1 or abs(y-b)>.1 for a,b in occupied)
    if free(item.x,item.y):return item.x,item.y
    for sx,sy in ((1,1),(-1,-1),(1,-1),(-1,1)):
        for n in range(1,len(occupied)+2):
            x,y=item.x+sx*n*step,item.y+sy*n*step
            if 0<=x<=width-item.w and 0<=y<=height-item.h and free(x,y):return x,y
    # Oversized or intentionally off-page objects can still be pasted.
    for n in range(1,len(occupied)+2):
        x,y=item.x+n*step,item.y+n*step
        if free(x,y):return x,y
    return item.x,item.y

MULTI_MIME = 'application/x-envelopestudio-selection+json'

def selection_encode(doc,items):
    rows=[]
    for item in items:
        row=json.loads(clipboard_encode(doc,item));row['group']=item.group;rows.append(row)
    return json.dumps({'version':1,'objects':rows}).encode('utf-8')

def selection_decode(data,doc):
    import uuid
    from .model import MAX_TOTAL
    if len(data)>MAX_TOTAL*2:raise ValueError('Clipboard selection is too large.')
    payload=json.loads(data)
    if payload.get('version')!=1 or not 0<len(payload.get('objects',[]))<=1000:raise ValueError('Invalid clipboard selection.')
    groups={};result=[]
    for row in payload['objects']:
        i=clipboard_decode(json.dumps(row).encode('utf-8'),doc)
        key=row.get('group','')
        if not isinstance(key,str) or len(key)>128:raise ValueError('Invalid clipboard group.')
        if key:i.group=groups.setdefault(key,uuid.uuid4().hex)
        result.append(i)
    return result

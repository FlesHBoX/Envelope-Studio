"""Pure composition operations in physical points. Groups are flat, not nested."""
import copy
import math
import uuid
from .editing import local_to_world, rotate


def bounds(items):
    pts=[local_to_world(i,x,y) for i in items for x,y in ((0,0),(i.w,0),(i.w,i.h),(0,i.h))]
    if not pts: raise ValueError('No objects selected.')
    xs,ys=zip(*pts)
    return min(xs),min(ys),max(xs),max(ys)


def expand_selection(items, ids):
    ids=set(ids); groups={i.group for i in items if i.id in ids and i.group}
    return [i.id for i in items if i.id in ids or (i.group and i.group in groups)]


def units(items):
    result={}
    for i in items: result.setdefault(('group',i.group) if i.group else ('item',i.id),[]).append(i)
    return list(result.values())


def translate(items,dx,dy):
    for i in items:i.x+=dx;i.y+=dy


def group(items):
    if len(items)<2 or any(i.locked for i in items):return False
    if len(units(items))==1:return False
    key=uuid.uuid4().hex
    for i in items:i.group=key
    return True


def ungroup(items):
    changed=False
    for i in items:
        if i.group:i.group='';changed=True
    return changed


def clone_items(items):
    result=copy.deepcopy(items); groups={}
    for i in result:
        i.id=uuid.uuid4().hex;i.locked=False
        if i.group:i.group=groups.setdefault(i.group,uuid.uuid4().hex)
    return result


def transform(items, anchor, scale=1.0, angle=0.0):
    """Apply a uniform similarity transform, retaining flips and exact geometry."""
    if not math.isfinite(scale) or scale<=0:raise ValueError('Invalid scale.')
    for i in items:
        cx,cy=i.x+i.w/2,i.y+i.h/2
        dx,dy=rotate((cx-anchor[0])*scale,(cy-anchor[1])*scale,angle)
        i.w*=scale;i.h*=scale
        i.x=anchor[0]+dx-i.w/2;i.y=anchor[1]+dy-i.h/2
        i.rotation=(i.rotation+angle+180)%360-180
        if i.kind=='text':i.font_size*=scale


def align(items, mode, target=None):
    """Align whole units to selection bounds or a supplied page rectangle."""
    if not items or any(i.locked for i in items):return False
    us=units(items) if target is None else [items]
    if target is None and len(us)<2:return False
    target=target or bounds(items)
    axis,index={'left':(0,0),'hcenter':(0,1),'right':(0,2),'top':(1,0),'vcenter':(1,1),'bottom':(1,2)}[mode]
    def coord(b):return (b[axis],(b[axis]+b[axis+2])/2,b[axis+2])[index]
    for u in us:
        delta=coord(target)-coord(bounds(u));translate(u,delta if axis==0 else 0,delta if axis else 0)
    return True


def distribute(items,axis):
    """Equal gaps between bounding boxes; outermost units remain fixed."""
    if any(i.locked for i in items):return False
    us=units(items)
    if len(us)<3:return False
    pairs=sorted(((bounds(u),u) for u in us),key=lambda pair:pair[0][axis])
    start=pairs[0][0][axis];end=pairs[-1][0][axis+2]
    sizes=[b[axis+2]-b[axis] for b,_ in pairs]
    gap=(end-start-sum(sizes))/(len(us)-1); cursor=start+sizes[0]+gap
    for (b,u),size in zip(pairs[1:-1],sizes[1:-1]):
        delta=cursor-b[axis];translate(u,delta if axis==0 else 0,delta if axis==1 else 0);cursor+=size+gap
    return True


def snap_delta(box,dx,dy,targets_x,targets_y,tolerance,grid=0):
    """Return corrected delta and snap line positions; nearest candidate wins."""
    out=[]; lines=[]
    for axis,delta,targets in ((0,dx,targets_x),(1,dy,targets_y)):
        coords=[box[axis]+delta,(box[axis]+box[axis+2])/2+delta,box[axis+2]+delta]
        candidates=[(t-c,t) for c in coords for t in targets]
        if grid>0:
            candidates.extend((round(c/grid)*grid-c,round(c/grid)*grid) for c in coords)
        best=min(candidates,key=lambda p:abs(p[0]),default=(float('inf'),None))
        if abs(best[0])<=tolerance:out.append(delta+best[0]);lines.append(best[1])
        else:out.append(delta);lines.append(None)
    return *out,*lines


def paste_delta(items, existing, width,height,step=7.2):
    from .editing import paste_position
    if len(items)==1:
        i=items[0];x,y=paste_position(i,existing,width,height,step);return x-i.x,y-i.y
    b=bounds(items); occupied={}
    for i in existing:occupied.setdefault((math.floor(i.x*10),math.floor(i.y*10)),[]).append((i.x,i.y))
    def free(dx,dy):
        for i in items:
            x,y=i.x+dx,i.y+dy;ix,iy=math.floor(x*10),math.floor(y*10)
            for xx in range(ix-1,ix+2):
                for yy in range(iy-1,iy+2):
                    if any(abs(x-a)<=.1 and abs(y-b)<=.1 for a,b in occupied.get((xx,yy),[])):return False
        return True
    if free(0,0):return 0,0
    for sx,sy in ((1,1),(-1,-1),(1,-1),(-1,1)):
        for n in range(1,int(max(width,height)/step)+2):
            dx,dy=sx*n*step,sy*n*step
            if b[0]+dx>=0 and b[1]+dy>=0 and b[2]+dx<=width and b[3]+dy<=height and free(dx,dy):return dx,dy
    for n in range(1,1001):
        if free(n*step,n*step):return n*step,n*step
    return 0,0

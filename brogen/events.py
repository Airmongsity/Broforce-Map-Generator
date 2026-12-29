"""Choose a single optional event on the final map. Coordinates refer to feet."""
import math, heapq
from . import encounters
from motion import common_walk, chain, Walk
from battle import cells, screen
from batch import VOC

REPLACE={VOC.index(v) for v in ('Bunker','Stone','Vault','CaveRock','Earth',
    'CaveEarth','CityBrick','CityEarth','CityRoad','DesertBrick','DesertEarth','DesertCaveRock')}


def inside(bounds,p):
    l,b,r,t=bounds
    x,y=p
    return l<=x<=r and b<=y<=t


def route(w,s,t,ban=None):
    p=w.solve(s,t,ban)
    return p and p['points']



# Native desktop observation at 908x512 and default zoom, in cells.
RX,RY=454/32,256/32

def survey_route(w,s,t):
    # Prefer a legible, supported route over a faster blind jump into a void.
    # Keep movement edges intact so both terrain models can independently replay it.
    distances={s:0.};previous={};queue=[(0.,s)]
    while queue:
        cost,p=heapq.heappop(queue)
        if cost!=distances[p]:continue
        if p==t:return w.output(chain(previous,p)[::-1])
        for q,price in w.g.get(p,{}).items():
            kind,steps=w.paths[p,q]
            unsupported=sum(1 for cell in steps if cell not in w.stops)
            penalty=unsupported*(1.2 if kind in ('fall','drift')else .16)
            c=cost+price+penalty
            if c<distances.get(q,float('inf'))-1e-7:
                distances[q]=c;previous[q]=p
                heapq.heappush(queue,(c,q))

def straight_on(w,origin,t,back,heading):
    # Test a credible continuation on the current layer, past the real exit
    # by half a screen. Heading can be negative on mirrored layouts.
    x0,y0=origin
    far=math.ceil(max(heading*t[0],heading*x0)+RX)
    if not 0<=heading*far<w.w:return
    def outside(kind,pts):
        return any(not (heading*x0-1<=heading*x<=far+5 and abs(y-y0)<=RY-2) for x,y in pts)
    costs,prev=w.search(origin,ban=outside)
    options=[p for p in costs if heading*p[0]>=far and p in w.stand and p in back]
    if not options:return
    dest=min(options,key=lambda p:(costs[p],p))
    waste=costs[dest]+back[dest]-back[origin]
    if waste<RX:return
    return dict(lead=w.output(chain(prev,dest)[::-1])['points'],point=list(dest),
                extra=round(waste,2),direct=round(back[origin],2))

def visible(p,view,shape):
    h,w=shape
    cx=max(RX,min(w-1-RX,view[0]))
    cy=max(RY,min(h-1-RY,view[1]))
    return abs(p[0]-cx)<RX and abs(p[1]-cy)<RY

def deployment(w,s):
    x,y=s
    return [max(0,x-1),max(0,y-1),min(w.w-1,x+2),min(w.h-1,y+2)]

def reveal_plan(pts, origin, goal):
    # How far does a supported route overshoot the flag before returning?
    # Count horizontal excursions on either side of both endpoints.
    lo,hi=sorted((origin[0],goal[0]))
    def distance(p):
        return max(p[0]-hi,lo-p[0])
    pivot=max(pts,key=lambda p:(distance(p),-abs(p[1]-goal[1])))
    reverse=distance(pivot)>=RX
    if reverse:
        return 'return',pivot
    if goal[0]<origin[0]:
        return 'left',None
    return None,None

def framing(pts, origin, goal, turn, shape):
    # When the flag and player fit, keep the player on screen and in control.
    # Reserve six cells overhead for a jumping Bro and two below the flag.
    low=[min(p[i] for p in pts) for i in (0,1)]
    high=[max(p[i] for p in pts) for i in (0,1)]
    zx=(high[0]-low[0]+6)/(RX*2)
    zy=(high[1]-low[1]+8)/(RY*2)
    zoom=round(max(1.1,zx,zy),2)
    if zoom<=1.85 and high[1]+6<shape[0]:
        x=(high[0]+low[0])//2
        y=(high[1]+low[1]+4)//2
        return 'overview',dict(kind='CameraMove',x=x,y=y,time=.63,zoom=zoom,delay=0.,
                hold=False,path=[[x,y,1.4,zoom]])
    # Show the destination. On a real U-turn, the second shot includes the
    # lower/upper landing where the player reverses course, not every rung.
    def seconds(a,b):
        return round(max(.75,min(1.9,math.dist(a,b)/33)),2)
    path=[[*goal,1.55,1.]]
    if turn and abs(turn[0]-goal[0])>=RX:
        path.extend([[*turn,seconds(goal,turn),1.15],[*turn,.55,1.15]])
    return 'flag then turn' if len(path)>1 else 'flag',dict(kind='CameraMove',
        x=goal[0],y=goal[1],time=seconds(origin,goal),zoom=1.,delay=.18,hold=True,path=path)

def guidance(ctx):
    s,t=ctx['s'],ctx['t'];a=ctx['a']
    if visible(t,s,a.shape[1:]):return None,{'reason':'visible on deployment'}
    if ctx['d']['view']['mission']['permanent']:return None,{'reason':'permanent obstruction'}
    w=common_walk(a,ctx['blocked'])
    route=survey_route(w,s,t)
    if not route:return None,{'reason':'no common static witness'}
    pts=route['points']
    reason,turn=reveal_plan(pts,s,t)
    # A nearly vertical objective can be confusing when there is also a
    # conventional rightward street. A genuinely straight ascent needs no cut.
    wrong=None
    if abs(t[0]-s[0])<=RX and abs(t[1]-s[1])>=RY:
        back,_=w.search(t,True)
        wrong=straight_on(w,s,t,back,1)
        if wrong and not reason:reason='vertical with competing street'
    if not reason:return None,{'reason':'ordinary forward progression'}
    shot,cam=framing(pts,s,t,turn,a.shape[1:])
    return dict(before=a,after=a,contact=list(s),target=list(t),subject='Finish',via=pts,
                purpose=reason,framing=shot,turn=turn,alternative=wrong,
                events=[dict(name='route_to_exit',enabled=True,box=deployment(w,s),actions=[cam])]),dict(purpose=reason,framing=shot)


def introduction(ctx):
    # Generated maps have no scripted spawn / tags for a named Mook.
    # PureEvil, heavy gunners, checkpoints and cages never imply a boss fight.
    actors=[o for o in ctx['scene']['objects'] if o['type']=='Miniboss']
    if not actors:return None,dict(reason='no authored boss in layout')
    a=ctx['a'];s=ctx['s'];t=ctx['t']
    w=common_walk(a,ctx['blocked'])
    route=w.solve(s,t)
    if not route:return None,dict(reason='no common intact approach')
    pts=route['points'];options=[]
    for o in actors:
        target=(o['x'],o['y'])
        if visible(target,s,a.shape[1:]):continue
        # Identify where a no-break approach actually passes the actor.
        def norm(p):
            return math.hypot((target[0]-p[0])/RX,(target[1]-p[1])/RY)
        j=min(range(len(pts)),key=lambda k:norm(pts[k]))
        if norm(pts[j])>1:continue
        for k,p in enumerate(pts[:j]):
            x,y=p
            if tuple(p) not in w.stand or not 1<norm(p)<1.55:continue
            if max(map(norm,pts[k:j+1]))>norm(p)+.05:continue
            if any(visible(target,q,a.shape[1:]) for q in pts[:k+1]):continue
            # A shallow approach zone on this deck. Do not span a second storey.
            box=[max(0,x-1),y,min(w.w-1,x+1),min(w.h-1,y+2)]
            if any(inside(box,q)for q in pts[:max(0,k-2)]):continue
            if any(inside(box,pos) for pos in (s,t)):continue
            contact=next(q for q in pts if inside(box,q))
            # Prefer arrival just before the actor enters the viewport.
            options.append((abs(norm(contact)-1.2),k,box,contact,target,o))
    if not options:return None,dict(reason='no distinct approach before first sight')
    _,k,box,contact,target,o=min(options,key=lambda q:q[:2])
    x,y=target
    shot=dict(kind='CameraMove',x=x,y=y,delay=0.,time=.85,zoom=1.,hold=True,
              path=[[x,y,2.,1.]])
    return dict(before=a,after=a,contact=contact,target=list(target),subject='Miniboss',
        variation=o['variation'],via=pts,events=[dict(name='boss_entrance',enabled=True,
            box=box,actions=[shot])]),dict(purpose='boss',variation=o['variation'])


def loaded(ctx,after):
    # Preserve the actual load-bearing footprint, including the three wide
    # door pad. The former exploratory distance buffer isn't a footprint.
    scene=ctx['scene']; old=ctx['a']
    for o in scene['objects']:
        if o['type'].startswith(('Parallax','CaveParallax','TreeFoliageBackground')):continue
        for u,v in set(cells(o))|{(o['x'],o['y'])}:
            if 0<=u<after.shape[2]and 1<=v<after.shape[1]:
                if old[0,v-1,u]!=after[0,v-1,u] or old[0,v,u]!=after[0,v,u]:raise ValueError('support loss')
    encounters.validate(dict(a=after,theme=scene['plan']['theme'],p=scene['plan']),scene['objects'])
    return Walk(screen(dict(a=after,p=scene['plan']),scene['objects']),grounded=True)

def aperture(ctx,left,width,y):
    # Missing cells are never emitted. Each edited column must actually lead
    # to a rest point rather than a pit or occupied block.
    f=ctx['a'][0];blocked=ctx['blocked'][0];bed=[];falls=[]
    for x in range(left,left+width):
        j=y
        while j>2 and f[j-1,x]in REPLACE:j-=1
        if j>=y or j<=2:return
        lo=j
        while lo>1 and blocked[lo-1,x]==0:lo-=1
        if lo>=j-1 or lo<2 or (x,lo)not in ctx['walk'].stand:return
        bed.append(j);falls.append(lo)
    if max(falls)-min(falls)>2:return
    # Largest observed cut depth in the source pattern. Uneven openings
    # only remove existing cells. The source grid is never modified.
    if y-min(bed)>21:return
    after=ctx['a'].copy()
    actions=[]
    for v in range(min(bed),y):
        for x in range(left,left+width):
            if v>=bed[x-left]:
                actions.append(dict(kind='Collapse',x=x,y=v,delay=0.))
                after[0,v,x]=0
    return after,dict(enabled=True,actions=actions),falls


def surprise(ctx):
    """Find a place where the terrain can give way at the player's feet.
    No warning, camera, time-slow, forced damage, teleport or weather action.
    """
    a=ctx['a'];s,t=ctx['s'],ctx['t'];w=ctx['walk']
    if not ctx['ordinary']:return None,dict(reason='no intact route')
    stands=w.stand;line=list(map(tuple,ctx['ordinary']))
    cols=range(2,a.shape[2]-5)
    offers=[]
    for x,y in sorted(set(line)&stands):
        x=int(x);y=int(y)
        if x not in cols or y<8 or y>=a.shape[1]-1:continue
        for n in (4,3):
            if not all((u,y) in stands for u in range(x-1,x+n+1)):continue
            if any(min(math.dist((u,y),s),math.dist((u,y),t))<9 for u in range(x,x+n)):continue
            q=aperture(ctx,x,n,y)
            if not q:continue
            after,event,heights=q
            if y-max(heights)<5 or y-min(heights)>19:continue
            if any(o['type']in ('SpawnPoint','CheckPoint','PureEvil','Cage') and
                x-1<=o['x']<=x+n and min(heights)-2<=o['y']<=y+2 for o in ctx['scene']['objects']):continue
            # Step sensor covers the foot row and immediate entry at one
            # tile of vertical tolerance. Tall jumps may miss it altogether.
            bounds=[x,y,x+n-1,y+1]
            hits=[j for j,p in enumerate(line)if inside(bounds,p)]
            if len(hits)<2:continue
            if not any(line[j][1]==y for j in hits):continue
            try:future=loaded(ctx,after)
            except (AssertionError,ValueError):continue
            if not route(future,s,t):continue
            routes=[route(future,(u,h),t)for u,h in zip(range(x,x+n),heights)]
            if not all(routes):continue
            # The existing start-goal road must admit an evasive alternative.
            # Distinguish a dry approach from a jump over an already broken floor.
            avoid=route(w,s,t,lambda k,trail:any(inside(bounds,p)for p in trail))
            leap=route(future,(x-1,y),(x+n,y),lambda k,trail:any(v<y for _,v in trail))
            if not avoid and not leap:continue
            mid=n//2
            below=(x+mid,heights[mid])
            escape=routes[mid]
            if not any(abs(u-below[0])>=3 and v<=below[1]+3 for u,v in escape):continue
            event['name']='underfoot'
            event['box']=bounds
            fight=[o for o in ctx['scene']['objects'] if o['type']in('Mook','MookDoor','WallOfGuns','HellEnemy') and
                   abs(o['y']-below[1])<=2 and abs(o['x']-below[0])<=9]
            value=min(2,len(fight))+.45*(n-3)+min(1,len(hits)/n)+.5*bool(leap)+.3*bool(avoid)
            offers.append((value,dict(events=[event])))
    msg=dict(candidates=len(offers))
    if not offers:return None,dict(msg,reason='no grounded ambush with recovery')
    return max(offers,key=lambda q:q[0])[1],msg


def plan(a, scene, start, goal, mode, mission=None):
    mode_fn={'guide':guidance,'boss':introduction,'trap':surprise}[mode]
    blocked=screen(dict(a=a,p=scene['plan']),scene['objects'])
    s,t=tuple(map(int,start)),tuple(map(int,goal))
    ctx=dict(a=a,scene=scene,s=s,t=t,blocked=blocked,d={'view':{'mission':mission or {'permanent':False}}})
    if mode=='trap':
        w=Walk(blocked,grounded=True)
        ctx.update(walk=w,ordinary=route(w,s,t))
    result,details=mode_fn(ctx)
    if result:
        return result['events'],{'guide':'展示终点所在位置','boss':'接近时展示小 Boss','trap':'踩上地面后发生塌陷'}[mode]
    skipped = {
        'visible on deployment': '出生时已能看见终点',
        'permanent obstruction': '接应区有不可破坏的障碍',
        'no common static witness': '未找到兼顾地形和物件的通路',
        'ordinary forward progression': '没有需要提示的折返或非常规终点',
        'no authored boss in layout': '本次布置没有 Miniboss',
        'no common intact approach': '未找到无破坏的接近路线',
        'no distinct approach before first sight': '没有合适的小 Boss 登场位置',
        'no intact route': '未找到无破坏的通路',
        'no grounded ambush with recovery': '没有找到塌陷后可以继续前进的落点',
    }
    return [], skipped.get(details.get('reason'), '当前地图不适合所选触发器')

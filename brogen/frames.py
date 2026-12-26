"""Shared landings. Infer relative outlines from pairs with the same middle floor."""
from functools import lru_cache
import numpy as np
from .placement import model
from .relief import floors

@lru_cache(None)
def library(theme,up):
    transitions=floors(theme)
    a=model('frames')[theme]
    # Relative to the current deck. Preserve the mirror sign over both steps.
    out=[]
    for i,j,under,wt in a:
        for rev in [False,True]:
            values=[]
            for idx in ((i,j) if up else (j,i)):
                w,l,r,h,stairs,wall=transitions[int(idx)][1]
                if not up:w,l,r=w+r-l,-l,-r
                if rev:l,r=-r,-l
                values.extend([w,l,r,h,int(idx),int(bool(stairs))])
            out.append([*values,rev,under,wt])
    return np.array(out).T

from .canvas import size

def weave(seed,theme,decks,joins,records,bounds,access):
    """Fit overlapping triples. Retain the street anchors and the available headroom.
    The same middle floor must work as the previous roof and the next base.
    """
    rng=np.random.default_rng([seed,78917])
    panels=model('sections')[theme+'_panels']
    transitions=floors(theme)
    from . import buried
    platforms=[]
    offset=0
    for district,(street,low,high) in enumerate(decks):
        left,right=max(3,bounds[district]+1),min(size()[0]-3,bounds[district+1]-1)
        for up,part in [(False,low),(True,high)]:
            start=offset
            offset+=len(part)
            if len(part)<2:continue
            w,l,r,h,i,si,v,m,n,k,j,sj,mir,under,weight=library(theme,up)
            fit=[street]
            chosen=[]
            for step in range(len(part)-1):
                x,X,y=fit[step]
                height=abs(y-part[step][2])
                second=abs(part[step][2]-part[step+1][2])
                if step:
                    a,b,_=fit[-1]
                    dist=abs(l-(a-x))+abs(r-(b-X))+abs(si-chosen[-1][2])*2
                    first=True
                else:
                    a,b=x+l,X+r
                    dist=0
                    first=(a>=left)&(b<=right)&(b-a>=6)&(b-a<=22)&(np.minimum(X,b)-np.maximum(x,a)>=5)
                    if up and (district,step) in access:first&=si>0
                c,d=a+m,b+n
                valid=first&(c>=left)&(d<=right)&(d-c>=6)&(d-c<=22)&(np.minimum(b,d)-np.maximum(a,c)>=5)
                if up and (district,step+1) in access:valid&=sj>0
                if not valid.any():break
                # Family-normalized kernel. Prefer the correct side of street
                # level without excluding shallow cellars and half-buried towers.
                delta=.4*abs(w-(X-x))+.78*(abs(height-h)+abs(second-k))+.72*dist+2*abs(under-int(not up))
                prob=weight*np.exp(-delta)*valid
                z=int(rng.choice(len(prob),p=prob/prob.sum()))
                if not step:
                    fit.append((int(a[z]),int(b[z]),part[0][2]))
                    chosen.append((int(i[z]),bool(mir[z]),si[z]))
                fit.append((int(c[z]),int(d[z]),part[step+1][2]))
                chosen.append((int(j[z]),bool(mir[z]),sj[z]))
            if len(chosen)!=len(part):continue
            if up:
                # Apply the learned heights jointly with the outline. Project
                # onto the available headroom, keeping at least two clear rows.
                total=street[2]
                for step,(idx,_,_) in enumerate(chosen,1):
                    total=min(total+transitions[idx][1][3],size()[1]-7-3*(len(part)-step))
                    fit[step]=(*fit[step][:2],total)
            if not up:platforms.extend(buried.platforms(theme,fit,chosen,left,right))
            part[:]=fit[1:]
            for step,(idx,rev,_) in enumerate(chosen):
                lo,hi=fit[step:step+2]
                if not up:lo,hi=hi,lo
                src,(_,_,_,_,stairs,wall),_=transitions[idx]
                share,centre=map(float,panels[idx])
                if rev:wall=wall[::-1];stairs=[1-u for u in stairs];centre=1-centre
                joins[start+step]=(lo,hi,stairs,wall,up,(share,centre))
                records[start+step].update(lo=lo,hi=hi,source=src,shared=True)
    align(seed,theme,decks,bounds,joins,records)
    return platforms

def align(seed,theme,decks,bounds,joins,records):
    """Propose a pair of aligned exits before rock, facades or ladders exist.
    Move a whole stack as a unit. Relative widths and floor offsets survive.
    A proposed exit still has to pass a two-route check after excavation.
    """
    import itertools
    table=model('frames')[theme+'_bridge']
    rng=np.random.default_rng([seed,38212])
    def options(i):
        (x,X,h),_,rows=decks[i]
        if not rows:return
        lo=max(3,bounds[i]+1)-min(a for a,b,y in rows)
        hi=min(size()[0]-3,bounds[i+1]-1)-max(b for a,b,y in rows)
        for dx in range(lo,hi+1):
            if min(X,rows[0][1]+dx)-max(x,rows[0][0]+dx)<5:continue
            for dz in range(max(-2,h+3-rows[0][2]),min(2,size()[1]-7-rows[-1][2])+1):
                for j,(a,b,y) in enumerate(rows):
                    yield a+dx,b+dx,y+dz,dx,dz,j
    candidates=[]
    for i in range(len(decks)-1):
        left,right=decks[i],decks[i+1]
        if not left[2] or not right[2]:continue
        for a,b in itertools.product(options(i),options(i+1)):
            if a[2]!=b[2] or a[2]<max(left[0][2],right[0][2])+3:continue
            u=b[0]-a[1]
            if not 2<=u<=table[:,0].max():continue
            move=abs(a[3])+abs(b[3])+abs(a[4])+abs(b[4])
            prior=np.average(np.exp(-abs(np.log(table[:,0]/u))*3),weights=table[:,2])
            cost=rng.exponential()*np.exp(.26*move)/prior
            candidates.append((cost,i,a,b))
    if not candidates:return
    _,i,left,right=min(candidates)
    for k,proposal in [(i,left),(i+1,right)]:
        street,low,rows=decks[k]
        offset=sum(len(lo)+len(hi) for st,lo,hi in decks[:k])+len(low)
        dx,dz,index=proposal[3:]
        prev=street
        for j,(x,X,y) in enumerate(rows):
            top=rows[j]=(x+dx,X+dx,y+dz)
            lo,hi,stairs,wall,up,panel=joins[offset+j]
            if j==index+1:
                wall=list(wall);wall[int(k==i)]=0
            joins[offset+j]=(prev,top,stairs,wall,up,panel)
            records[offset+j].update(lo=prev,hi=top)
            prev=top

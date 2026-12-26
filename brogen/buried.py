"""Retain open landing ends separately from the extent of the excavation."""
import numpy as np
from .placement import model
from .relief import floors

def platforms(theme,fit,chosen,left,right):
    rows=model('landings')[theme]
    table=floors(theme)
    if len(table)!=len(rows):raise ValueError('Retrain landings with current floors')
    result=[]
    for j,(idx,rev,_) in enumerate(chosen,1):
        a,b,cover,below=rows[idx]
        # These strips came from open platforms in a larger roofed volume.
        # A closed wall, bed of rock or one-cell notch is insufficient.
        if cover<1 or min(a,b)<2 or below<1:continue
        if rev:a,b=b,a
        l,r,y=fit[j]
        w=table[idx][1][0]
        result.append((l,r,y,w,max(left,l-int(a)),min(right,r+int(b))))
    return result

def separate(platforms,floor,slabs,cut,ladders,links):
    for l,r,y,w,a,b in platforms:
        # Keep continuous access at each connected gallery. Free
        # platform ends can instead use their native footprint.
        fixed=any((l==q and y==z)or(r==p and y==h)for p,q,h,z in links)
        support=[x for x,lo,hi in ladders if y in (lo,hi)and l<=x<r]
        if not fixed and w<r-l:
            mid=(l+r-w)//2
            lo=min([mid]+[x-1 for x in support])
            hi=max([mid+w]+[x+2 for x in support])
            slabs[y-1,l:max(l,lo)]=False
            slabs[y-1,min(r,hi):r]=False
        # Allow the existing shared volume to extend sideways
        # at the level of the original walk, without a trench below.
        floor[a:b]=np.minimum(floor[a:b],y)
        if not fixed:
            # A suspended floor needs real headroom below the deck.
            y0=max(2,y-3)
            if y>=5 and not slabs[y0-1:y-1,l:r].any():
                floor[l:r]=np.minimum(floor[l:r],y0)
                cut[y0:y-1,l:r]|=slabs[y-1,l:r]

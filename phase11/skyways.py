"""Try a horizontal cut across two buildings. Preserve the lower way."""
from field import Walk,np
from brogen.placement import model
from brogen.relief_metrics import spans

def branches(board,s,t,span):
    """Search again on final collision data. Report only proven alternatives."""
    if not span:return
    l,r,y=span
    if not np.isin(board[0,y,l:r],[1,7,61,64,74]).all():return
    x=(l+r)//2
    w=Walk(board)
    up=w.solve(s,t,ban=lambda _,trail:any(i==x and z!=y+1 for i,z in trail))
    down=w.solve(s,t,ban=lambda _,trail:any(i==x and z>=y for i,z in trail))
    return dict(upper=up,lower=down)

def connect(a,decks,s,t,theme,seed):
    f,b=a
    table=model('frames')[theme+'_bridge']
    choices=[]
    rng=np.random.default_rng([seed,89921])
    # Collect actual facing ledges including extensions inside a hill.
    for y in range(5,f.shape[0]-6):
        if not np.isin(f[y],[2,9]).any():continue
        for l,r in spans(f[y]==0):
            if l<7 or r>a.shape[2]-7 or r-l<2 or r-l>max(table[:,0]):continue
            if not np.isin(f[y,[l-1,r]],[2,9]).all():continue
            if not np.isin(f[y,l-3:l],[2,9,4]).all() or not np.isin(f[y,r:r+3],[2,9,4]).all():continue
            if not np.isin(f[y+1:y+3,l-3:r+3],[0,4]).all() or b[y:y+3,l:r].any():continue
            if (f[y-2:y,l:r]==0).all(0).mean()<table[:,1].min():continue
            if not any((left[0][1]<=r and right[0][0]>=l) and
                       any(x<l<=u and z==y+1 for x,u,z in [left[0]]+left[2]) and
                       any(x<=r<u and z==y+1 for x,u,z in [right[0]]+right[2])
                       for left,right in zip(decks,decks[1:])):continue
            likelihood=np.average(np.exp(-abs(np.log(table[:,0]/(r-l)))*3),weights=table[:,2])
            choices.append((rng.exponential()/likelihood,l,r,y))
    if not choices:return
    old=Walk(a)
    src=old.search(s)[0]
    for _,l,r,y in sorted(choices):
        left,right=(l-2,y+1),(r+1,y+1)
        if left not in src and right not in src:continue
        q=a.copy()
        q[0,y,l:r]=rng.choice([1,7])
        w=Walk(q)
        lower=w.solve(s,t,ban=lambda _,path:any(x==(l+r)//2 and z>=y for x,z in path))
        if not lower:continue
        high=w.solve(s,left);last=w.solve(right,t)
        if not high or not last or any(l<=x<r and z==y+1 for x,z in high['points']+last['points']):continue
        across=w.solve(left,right)
        if not across or not any(x==(l+r)//2 and z==y+1 for x,z in across['points']):continue
        old_cost=old.search(left)[0].get(right)
        # A jump already serving both buildings needs no redundant bridge.
        if old_cost is not None and old_cost-across['cost']<=4:continue
        f[y,l:r]=q[0,y,l:r]
        return dict(span=[l,r,y],old=old_cost,upper=high['cost']+across['cost']+last['cost'],lower=lower['cost'])

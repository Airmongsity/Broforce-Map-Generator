"""Structural roles, pre-theme tile palette and per-floor semantic predictions."""
import numpy as np
from scipy.special import softmax
from functools import lru_cache

TH=['Jungle','Forest','City','Desert','BurningJungle','Hell']
THEMES=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.],[0.,0.,1.],[1.,1.,0.],[1.,0.,1.]])
LUT=np.full((256,256),5,dtype=np.uint8)
for j in [0,56]:
    LUT[j,:]=2
    LUT[j,[0,56]]=0
    LUT[j,[20,32,76]]=1
LUT[[13,26,28,35,36,49,50,59,70,77]]=3
LUT[[12,48,66,67]]=4
LUT[[4,51,55,60,79]]=6
LUT[[1,7,61,64,74]]=7

def decode(pred,a,known,theme):
    table={
      "Jungle":[20,15,13,12,9,4,1],"Forest":[20,47,13,12,2,4,7],
      "BurningJungle":[20,15,13,12,9,4,1],"Desert":[76,75,77,67,73,79,1],
      "City":[20,62,59,12,54,60,61],"Hell":[20,15,50,48,9,51,1]}
    palette=table[theme].copy()
    supports=[[20,32,76],[15,16,17,18,19,38,47,62,75],[13,26,28,35,36,49,50,59,70,77],[12,48,66,67],[2,5,6,9,54,57,73],[4,51,55,60,79],[1,7,61,64,74]]
    for j,allowed in enumerate(supports):
        layer=a[int(j<2)]
        votes=np.bincount(layer[known],minlength=256)[allowed]
        if votes.sum()>0:palette[j]=allowed[votes.argmax()]
    out=np.zeros_like(a)
    for j,material in enumerate(palette):
        out[int(j<2)][pred==j+1]=material
    out[:,known]=a[:,known]
    if (pred==6).any():
        from scipy.ndimage import distance_transform_edt
        backed=(pred==1)|(pred==2)|(a[1]!=0)
        if backed.any():
            nearest=distance_transform_edt(~backed,return_distances=False,return_indices=True)
            value=out[1][tuple(nearest)]
            d=distance_transform_edt(~backed)
            sel=(pred==6)&~known&(d<=2)
            out[1,sel]=value[sel]
    return out


@lru_cache(None)
def floor_model():
    # Learned 3-by-5 background convolution and eight relative-height biases.
    return np.array([0.18859785795211792, 0.407138854265213, 0.5326614379882812, 0.4517574608325958, 0.21050149202346802, -0.8182821273803711, -0.9040477871894836, -1.4444748163223267, -0.9221355319023132, -0.8255943655967712, 0.6335437297821045, 0.7026578187942505, 1.7626782655715942, 0.7016474604606628, 0.6550760865211487]), np.array([-5.070273399353027, -3.266592025756836, -2.916680335998535, -3.2162063121795654, -3.6159040927886963, -3.8373820781707764, -4.295989036560059, -4.510317802429199])

def columns(z,mask,seed,common_height):
    # Same previous sample and unmodified CDFs for both comparisons. One draw
    # per segment vs one per column. Only a proposed upper deck stroke is emitted.
    weights,bias=floor_model();rng=np.random.default_rng([seed,95171])
    solid=np.isin(z,[3,4,5,7])
    floor=np.isin(z,[5,7])&~np.roll(solid,-1,0)
    floor[:,1:-1]|=(z[:,1:-1]==6)&floor[:,:-2]&floor[:,2:]
    f=np.zeros_like(mask);proposals=[];H,W=z.shape
    bg=np.isin(z,[1,2,6])
    for y in range(2,H-10):
        for x,r in np.flatnonzero(np.diff(np.r_[0,floor[y],0])).reshape(-1,2):
            if x<2 or r>W-2 or not 4<=r-x<=24 or not mask[y+2:y+10,x:r].any():continue
            crop=bg[y+1:y+11,x-2:r+2]
            fg=np.lib.stride_tricks.sliding_window_view(crop,(3,5)).reshape(8,r-x,15).transpose(1,0,2)
            pr=softmax(np.column_stack([np.zeros(r-x),fg@weights+bias]),axis=-1)
            t=rng.random(r-x)
            h=((t[0] if common_height else t[:,None])>pr.cumsum(1)).sum(1).clip(0,8)
            f[y+h[h>0]+1,np.arange(x,r)[h>0]]=True
            proposals.append([int(x),int(y),h.tolist()])
    return f&mask,proposals

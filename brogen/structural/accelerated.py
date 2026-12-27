"""Latent layout conditioning. PyTorch backend, loaded lazily on the first request."""
import math
from functools import lru_cache
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from .common import columns,THEMES

DEV='cuda'
def conv(i,o,stride=1):
    return nn.Sequential(nn.Conv2d(i,o,3,stride,1,bias=False),nn.GroupNorm(8,o),nn.SiLU())

class Res(nn.Module):
    def __init__(self,n):
        super().__init__()
        self.f=nn.Sequential(conv(n,n),nn.Conv2d(n,n,3,1,1,bias=False),nn.GroupNorm(8,n))
    def forward(self,x):return F.silu(x+self.f(x))

class Net(nn.Module):
    def __init__(self):
        super().__init__()
        self.a=nn.Sequential(conv(28,32),Res(32))
        self.b=nn.Sequential(conv(32,48,2),Res(48))
        self.c=nn.Sequential(conv(48,64,2),Res(64),Res(64),Res(64))
        self.d=nn.Sequential(conv(112,48),Res(48))
        self.e=nn.Sequential(conv(80,32),Res(32),nn.Conv2d(32,8,1))
    def forward(self,x):
        a=self.a(x)
        b=self.b(a)
        c=self.c(b)
        d=self.d(torch.cat([b,F.interpolate(c,size=b.shape[2:])],1))
        return self.e(torch.cat([a,F.interpolate(d,size=a.shape[2:])],1))


@lru_cache(maxsize=1)
def get_net():
    net=Net()
    with np.load(Path(__file__).with_name('weights.npz'),allow_pickle=False) as f:
        net.load_state_dict({k:torch.from_numpy(f[k]) for k in f.files})
    return net.eval().to(DEV,memory_format=torch.channels_last)

def strokes(z,v):
    solid=(z>=3)&(z!=6)&v
    free=(~solid)&v
    deck=((z==5)|(z==7))&v
    rung=(z==6)&v
    above=free.roll(-1,1);above[:,-1]=False
    top=solid&above
    occupied=(free&((z==1)|(z==2)))|rung
    return solid,free,deck,rung,top,occupied
def level(z,v):
    solid,free,deck,rung,top,room=strokes(z,v)
    return torch.stack([solid&~deck,room,deck,rung],1).float()
def region(z,v):
    # Spatial average statistics at neighborhood and scene scale.
    y=level(z,v)
    return F.avg_pool2d(y,(9,11),1,(4,5),count_include_pad=False),y.mean((2,3),keepdim=True)
def common(r,mask,axis):
    # Exactly one random draw for a contiguous run, with no wrap at either end.
    col=torch.arange(r.shape[axis],device=r.device).view([1,-1,1] if axis==1 else [1,1,-1])
    first=mask&~mask.roll(1,axis)
    return r.gather(axis,torch.where(first|(col==0),col,0).cummax(axis).values)
def hints(z,v,prob,uniform,shared,anchors):
    solid,free,deck,rung,top,room=strokes(z,v)
    ud,ul=uniform
    # The same marginal reveal probability whether decisions are tied or independent.
    ledge=top&(deck|room.roll(-1,1))
    hd=torch.where(shared,common(ud,ledge,2),ud)<prob
    hl=torch.where(shared,common(ul,rung,1),ul)<prob
    platform=ledge&hd
    ladder=rung&hl
    head=platform.roll(1,1);head[:,0]=False
    return torch.stack([platform|anchors[:,0],ladder,head|anchors[:,1],anchors[:,2]],1).float()
def feat(regionals,globalstats,guide,v):
    return torch.cat([regionals*2,globalstats.expand_as(regionals)*2,guide*1.5],1)*v[:,None]

def pad(z,m):
    return torch.tensor(np.stack(z),device=DEV)
@torch.inference_mode()
def render(net,scenes,drafts,plans,seed,mode,anchor=None,allowed=None,steps=38):
    a,v,m,x,y,t=map(np.stack,zip(*scenes))
    # Neither proposal can read interior reference cells.
    n,h,w=a.shape;zs=pad(drafts,m);guide=pad(plans,m)
    c=torch.as_tensor(np.stack((x,y),-1),device=DEV,dtype=torch.float32)
    ht=[];height=[]
    for j in range(n):
        if mode in ('iid','coupled'):
            top,r=columns(plans[j],m[j],seed+j,mode=='coupled')
        else:top,r=np.zeros_like(m[j]),[]
        ht.append(top);height.append(r)
    a,v,m,t=[torch.as_tensor(z,device=DEV)for z in (a,v,m,t)]
    a=a.long();t=t.long()
    seen=(torch.eye(8,device=DEV)*2-.25)[a.masked_fill(m,0)]
    zs=torch.where(m,zs,a)
    guide=torch.where(m,guide,a)
    reg,glb=region(zs,v)
    if mode=='mass_only':guide=torch.where(m,torch.zeros_like(a),a)
    gen=torch.Generator(device=DEV).manual_seed(seed+99104)
    uniform=torch.rand(2,n,h,w,generator=gen,device=DEV)
    groups=mode!='separate'
    obs=torch.zeros((n,3,h,w),device=DEV,dtype=torch.bool) if anchor is None else torch.tensor(np.stack(anchor),device=DEV).bool()
    # Identical planner and floor cues in iid/coupled; only the proposed next-level heights change.
    obs[:,0]|=pad(ht,m)
    obs[:,1]|=pad(ht,m).roll(1,1)
    guide_strength=.66 if mode not in ('mass_only','detail') else (.0 if mode=='mass_only' else 1.)
    strokes_in=hints(guide,v,guide_strength,uniform,torch.tensor(groups,device=DEV),obs)
    if mode=='nocues':
        strokes_in.zero_();glb.zero_();reg.zero_()
    context=feat(reg,glb,strokes_in,v)
    pos=torch.cat([m[...,None],v[...,None],c,torch.ones_like(m[...,None]),torch.tensor(THEMES,dtype=torch.float32,device=DEV)[t][:,None,None].expand(-1,h,w,3)],-1)
    z=torch.randn((n,h,w,8),device=DEV,generator=torch.Generator(device=DEV).manual_seed(seed))
    steps=np.linspace(.997,.067,steps+1)*np.pi/2
    if allowed is not None:
        assert allowed.shape==(n,h,w,8) and np.all(allowed.any(-1))
        deny=torch.as_tensor(~allowed,device=DEV)
    for u,s in zip(steps,steps[1:]):
        pos[...,4]=u*2/np.pi
        data=torch.cat([torch.where(m[...,None],z,seen)*v[...,None],pos,context.permute(0,2,3,1)],-1)
        out=torch.cat([net(b.permute(0,3,1,2))for b in data.split(16)]).permute(0,2,3,1).float()
        if allowed is not None:out.masked_fill_(deny,-1e4)
        target=F.softmax(out/.98,-1)*2-.25
        residual=(z-math.cos(u)*target)/math.sin(u)
        z=math.cos(s)*target+math.sin(s)*residual
    return torch.where(m,out.argmax(-1),a).byte().cpu().numpy(),strokes_in.cpu().numpy(),height

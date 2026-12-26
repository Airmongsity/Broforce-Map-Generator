"""Held jumps. Compute feet displacement from the local Player/Bro movement rules."""
import math
def trajectory(fps=60,speed=110,force=260,hold=.123):
    dt=min(1/fps,.0334);y=0;v=force;time=0
    result=[(0.,0.)]
    while y>-3*16:
        if time<hold:v=force
        v=max(-400,v-1100*dt)
        y+=v*dt;time+=dt
        result.append((time*speed/16,y/16))
    return result
def runout(points,h):
    for i,((x,y),(u,v)) in enumerate(zip(points,points[1:])):
        if y>=h>=v and y>v:
            return x+(u-x)*(y-h)/(y-v)
    raise ValueError(h)
def make_arcs():
    data=trajectory()
    result={}
    # Tile d apart means d-1 EMPTY tiles. Edge takeoff and edge contact are allowed.
    for delta in (0,1,2,3,-1,-2):
        dist=runout(data,delta)
        for dx in range(3,2+math.floor(1.33*dist)):
            if (dx<=3 and delta<=1 and delta>=0):continue
            pts=[];a=b=0
            for x,y in data[1:]:
                # Keep an unbroken digital sweep. Rise in the previous column; descend in the next.
                ix=min(dx,math.floor(x*dx/dist+.5));iy=math.floor(y+.19)
                if x>=dist:ix=dx;iy=delta
                while b<iy:b+=1;pts.append((a,b))
                while a<ix:a+=1;pts.append((a,b))
                while b>iy:b-=1;pts.append((a,b))
                if x>=dist:break
            result['held_%d_%d'%(dx,delta)]=(tuple(pts),dx-1>math.floor(dist))
    return result
HELD=make_arcs()

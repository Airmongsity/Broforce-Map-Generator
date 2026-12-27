"""Deployment geometry only. No frequencies, preferences, sites or seeds.
Bounds are conservative reservations in tiles, not Unity collision bounds.
Missing entries are unverified, not a claim that an asset does not exist.
"""
from typing import NamedTuple
from functools import lru_cache
from .scenery import ROOM,STREET,CARS

class Space(NamedTuple):
    left:int=0
    right:int=0
    height:int=2
    rise:int=0  # anchor relative to the lowest occupied row
    support:str='floor'

@lru_cache(None)
def envelopes(theme):
    out={}
    def put(kind,ids,box=Space()):
        for v in ids:out[kind+'#'+str(v)]=box
    if theme=='Hell':
        put('HellEnemy',[0,1,5])
        put('HellEnemy',[3,4,6,10,11],Space(1,1,3))
        put('HellEnemy',[8,9],Space(1,1,3,1,'air'))
        put('HellEnemy',[12,13],Space(2,2,12,3))
        put('HellDecoration',[14,17,4,5,6],Space(1,1,3))
        put('HellDecoration',[18],Space(0,0,2,1,'ceiling'))
    else:
        # 3/6/13 are managed by the gun and reward planner. 12 raises a
        # SkinnedMook.Start exception in the local native probe.
        put('Mook',[0,1,2,4,5,7,8,9,10,14,16,17,18,21])
        put('Mook',[19,20,23],Space(1,1,3))
        put('Miniboss',[0],Space(4,4,7,1))
        put('Miniboss',[1],Space(3,3,6,2,'air'))
        put('Miniboss',[2],Space(2,2,4))
        put('Miniboss',[4],Space(4,4,7))
    put('PureEvilDecor',[0],Space(1,1,3))
    put('PureEvilDecor',[1,2,3,4],Space(1,1,2))
    put('BackgroundWindowStone',range(3),Space(1,1,3,1,'wall'))
    hanging={'Hell':[1,2,3,4],'Forest':[0],'City':[1],'Desert':[6],'Jungle':[2],'BurningJungle':[1]}
    put('HangingDoodads',hanging[theme],Space(0,0,2,1,'ceiling'))
    if theme in ROOM:
        for kind,lookup,mode in [('IndoorDoodad',ROOM,'indoor'),('OutdoorDoodad',STREET,'outside')]:
            for v,l,r,n in lookup[theme]:put(kind,[v],Space(l,r,n,0,mode))
        put('OutdoorDoodad',CARS.get(theme,()),Space(2,2,3,0,'road'))
    else:
        put('IndoorDoodad',range(7 if theme=='Forest' else 8),Space(0,0,2,0,'indoor'))
        put('OutdoorDoodad',range(12 if theme=='Forest' else 9),Space(1,1,2,0,'outside'))
    return out

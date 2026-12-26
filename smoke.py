"""Exercise the portable compiler in a disposable workspace without editing saved maps."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
from brogen import backend as b,canvas

def main():
    if not __debug__:raise SystemExit('Please run without -O')
    if os.getenv('BFC_RENDER_DIR'):raise SystemExit('Unset BFC_RENDER_DIR for this offline test.')
    with TemporaryDirectory() as temp:
        b.root=Path(temp)
        b.mounts[0]=('',b.root,b.mounts[0][2])
        # Use the same section planner, export, re-open and inspect both arrays.
        q=b.preview(19802,'section','Forest',0,'standard')
        g=b.create(19802,1,'section','Forest',0,'standard')
        v=g['entries'][0]['new']
        a=b.hills.extract(b.root/v['file'])
        assert a.shape==(2,60,100)
        assert b.hills.sha(a.tobytes())==v['terrain']
        assert v['routes']==q['routes']
        assert (b.root/v['png']).stat().st_size>0
        assert b.catalog(live=True)[0]['entries'][0]['new']['terrain']==v['terrain']
        assert v['mission']==q['mission'] and v['mission']['flag']==q['goal']
        print('Forest 19802 OK', v['terrain'],len(v['objects']),'objects')
        # Crossing through the bank on a lower storey must still be possible.
        pts=[[12,22],[43,22],[54,22],[54,13],[43,13],[23,13],[12,13],[12,8],[27,8]]
        opts=dict(width=119,height=71,weather='Night')
        args=(37891,1,'fold','City')
        v=b.create(*args,0,'standard',pts,**opts)['entries'][0]['new']
        assert v['actualWeather']=='Night' and v['mission']['flag']==pts[-1]
        board=b.hills.extract(b.root/v['file'])
        assert board.shape==(2,71,119) and board[0,21,43] and not board[0,13,43]
        assert board[0,12,43] and not board[0,8,27]
        seq=iter(v['design'][0]['points'])
        assert all(any(x==y for y in seq) for x in pts)
        opts.update(source=dict(file=v['file'],terrain=v['terrain']),weather='Day')
        r=b.create(*args,1,'standard',pts,**opts)['entries'][0]['new']
        assert r['terrain']==v['terrain'] and r['actualWeather']=='Day'
        assert v['mission']['goal']==r['mission']['goal'] and canvas.size()==(100,60)
        print('City custom dimensions, ordered underpass, weather and remix OK')

if __name__=='__main__':main()

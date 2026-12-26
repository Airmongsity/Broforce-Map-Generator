"""Save a cave with the identical foreground and added view layers."""
from batch import extract,bfc,VOC,np
from campaign import entry
from xml.etree import ElementTree as ET

def clamp(x,y):
    from brogen.canvas import size
    width,height=size()
    return (min(width-15,max(15,x)),min(height-9,max(8,y)))

def variant(src,dest,b,items):
    doc=bfc.load(src)
    m=bfc.levels(doc)[0]
    dd=m.find('DoodadList')
    old=[ET.tostring(node) for node in dd]
    for row in items:entry(dd,row)
    bfc.replace_grids(m,*np.array(VOC)[b.transpose(0,2,1)].tolist())
    bfc.save_campaign(str(dest),doc.header,doc)
    assert np.array_equal(extract(dest),b)
    chk=bfc.levels(bfc.load(dest))[0]
    assert [ET.tostring(n) for n in chk.find('DoodadList')][:len(old)]==old
    assert not len(chk.find('TriggerList')) and len(chk.find('DoodadList'))==len(old)+len(items)

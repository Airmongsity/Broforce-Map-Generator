"""Local generation and audit trail. Never score or prune candidate seeds."""
import random,datetime,uuid,math
from engine import P,generate,read,find_paths,default,dump,CAMPAIGNS,sha,np,json
KINDS=('ridge','branch','forma','fold')
TITLES={'ridge':'层叠要塞','branch':'悬崖石林','forma':'山腹通道','fold':'跨层折返'}
THEMES=('Forest','Jungle')
def choose(seed):
    block,i=divmod(seed,4)
    types=list(KINDS)
    random.Random((block%(1<<64))^0x8905762).shuffle(types)
    return types[i]

"""Local BroGen workbench entry."""
import sys
from urllib.parse import urlsplit
import adapter11

sys.path.insert(1,str(adapter11.root.parent/'workbench'))
from host import Local as Base,main

class Local(Base):
    backend=adapter11

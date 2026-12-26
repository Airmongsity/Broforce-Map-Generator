"""Run the existing workbench using its established assets and save paths."""
from . import backend
from phase11.server import Local,main

if __name__=='__main__':
    if not __debug__:raise SystemExit('Run without -O to enable generation checks.')
    main(Local)

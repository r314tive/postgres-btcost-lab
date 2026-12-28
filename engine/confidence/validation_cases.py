"""Declare fresh validation inputs before looking at comparisons."""
import cases
from pathlib import Path
import sys
valid={
 'neighbor': (1037,0,'fresh',1,6),
 'small':    (113,0,'fresh',1,7),
 'short':    (352,2,'fresh',1,7),
 'middle':   (491,0,'fresh',1,7),
 'near':     (598,6,'fresh',1,7),
 'rare':     (809,0,'fresh',1,7),
 'long':     (1122,0,'fresh',1,7),
 'longfew':  (1019,9,'stale',1,7),
 'warm':     (772,65,'fresh',1,7),
 'hidden':   (1079,82,'stale',1,7),
 'popular':  (1041,506,'fresh',1,7),
 'stale':    (1041,506,'stale',1,7),
 'refresh':  (1041,506,'refresh',1,7),
 'medium':   (654,189,'fresh',1,7),
 'uptick':   (420,284,'stale',1,7),
 'both':     (1184,163,'fresh',1,7),
}
stress={
 'skip4': (1093,0,'fresh',4,7),
 'skip16': (1093,0,'fresh',16,7),
 'skip64': (1093,0,'fresh',64,7),
 'skew4': (1093,505,'stale',4,7),
 'skew16': (1093,505,'stale',16,7),
 'skew64': (1093,505,'stale',64,7),
 'wide': (2009,0,'fresh',1,7),
 'widepop': (2009,637,'stale',1,7),
}
if __name__=='__main__':
    assert not set(v[0] for v in cases.train().values()) & set(v[0] for v in valid.values())
    for name,group in [('kvalid',valid),('kstress',stress),('klife',{'life':(912,1,'fresh',1,7)})]:
        cases.write(group,Path(sys.argv[1])/name,True)

"""Falsify the assumption that all old index entries came from updates."""
import sys
from pathlib import Path
import fixtures
from fixtures import aliasing,design,label


def cells():
    source=aliasing.cells()
    out={}
    for k,s in source.items():
        first=b"UPDATE acct SET ver = 2000 + i\n        WHERE tenant = 1 AND ver = previous_ver;"
        if s.count(first)!=1:
            raise ValueError(k)
        replacement=b"""DELETE FROM acct WHERE tenant = 1 AND ver = previous_ver;
        IF NOT FOUND THEN RAISE EXCEPTION 'missing original'; END IF;
        INSERT INTO acct VALUES (1,'account-code-with-long-name-'||lpad('7',40,'0'),2000+i,'x');"""
        out[k.replace("t002844","replace7")]=s.replace(first,replacement)
    return label(out)


if __name__=="__main__":
    design.save(cells(),Path(sys.argv[1])/"reinsert")

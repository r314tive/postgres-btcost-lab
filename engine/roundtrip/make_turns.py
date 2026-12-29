"""Use the same workers, clock, masks and counters as the placement test."""
from pathlib import Path
import sys
import turns
import make_client
import surround


def program(*,first=False):
    body = (make_client if first else surround).program().decode()
    start = body.index("    policy=profile==PIN ? code : WIDE;")
    end = body.index("    reports=mmap",start)
    body = body[:start]+"    turns_group(code);\n"+body[end:]
    flow = (turns.HERE/"pipeline.c").read_text(encoding="utf-8")
    edits = (
        ("Synchronous libpq clients","Pipelined libpq clients"),
        ("int hot, pid;", "int hot, pid, syncs;"),
        ('names[a],"SELECT * FROM acct WHERE code=$1 AND ver=$2",',
         'names[a],a ? "SELECT * FROM acct WHERE code=$1 AND ver=$2" :\n'
         '                 "SELECT 1 AS tenant, $1::text AS code, $2::integer AS ver, \'x\'::text AS pad",'),
        ("after*calls*(R/2)","after*calls*8"),
        ("app(a);","app(1);"),
        ("app(b->arm);","app(1);"),
        ("static void worker(",flow+"\nstatic void worker("),
        ("for (int i=0;i<calls;++i) bindrow(b->arm,keys[i]);",
         "s->syncs=exchange(b->arm,keys);"),
        ("b->stats[w][i]);\n            putchar(']');",
         'b->stats[w][i]);\n            printf(",%d]",s->syncs);'),
        ("argc!=12","argc!=13"),
    )
    for old,new in edits:
        if body.count(old)!=1:
            raise ValueError(old)
        body = body.replace(old,new)
    return body.encode()


if __name__=="__main__":
    with Path(sys.argv[1]).open("xb") as f:
        f.write(program())

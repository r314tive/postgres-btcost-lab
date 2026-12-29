"""Reuse the frozen width client. Change the groups, masks and observations."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def program():
    body = (HERE.parent/"scaling/scale.c").read_text(encoding="utf-8")
    a,b = body.index("static int selected("),body.index("static void app(")
    masks = (HERE/"location.c").read_text(encoding="utf-8")
    body = body[:a]+masks+"\n"+body[b:]
    edits = (
        ("WIDE, FOUR, PAIRED, TWO, LONG, PLAIN",
         "WIDE, FOUR, TOGETHER, ACROSS, HALF, ONE, APART, FREE"),
        ("stats[MAX_READERS][6]", "stats[MAX_READERS][12]"),
        ("selected(w,i))","selected(w,i,0))"),
        (r'printf("],\"sessions\":[");', r'''printf("],\"backend_cpus\":[");
        count=0;
        for (int i=0;i<CPUs;++i)
            if (selected(w,i,1)) printf("%s%d",count++?",":"",cpu[i]);
        printf("],\"sessions\":[");'''),
        ("i<6;++i) printf(", "i<12;++i) printf("),
        ("n=profile==PIN ? 4 : code;", "n=code<ONE ? 4 : 1;"),
        ("policy>PLAIN", "policy>FREE"),
        ("calls=(policy==LONG ? 3840 : 960)/n;", "calls=960/n;"),
        ("argc<5", "argc!=12"),
        ("profile<0 || profile>STARTUP", "profile!=PIN"),
    )
    for old,new in edits:
        if body.count(old)!=1:
            raise ValueError(old)
        body = body.replace(old,new)
    return body.encode()


if __name__=="__main__":
    with Path(sys.argv[1]).open("xb") as f:
        f.write(program())

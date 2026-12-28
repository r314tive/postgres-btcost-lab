"""Time all control calls and preparations as well as validated statement results."""
import hashlib
if __package__:from . import cold_pq as orig
else:import cold_pq as orig
assert orig.fingerprint()=='ec4c1c6ce14db705385d75b689e38f384f18a2cd4ad70af863b9aad265cd2ad3'
CODE=orig.CODE[:orig.CODE.index('        if (line[0]')]+r'''        char name[2]={line[1],0};
        if (line[0]=='!' || line[0]=='@') {
            uint64_t now=stamp();
            if (line[0]=='!') r=PQprepare(c,name,line+2,2,NULL);
            else r=PQexec(c,line+1);
            uint64_t ns=stamp()-now;
            check(c,r);
            printf("[{\"Plan\":{\"ns\":%llu}}]\n",(unsigned long long)ns);
        } else if (line[0]=='?') {
'''+orig.CODE[orig.CODE.index('            char *argv'):orig.CODE.index("        } else if (line[0]=='#')")].replace('argv[0]=line+1','argv[0]=line+2').replace('PQexecPrepared(c,"probe"','PQexecPrepared(c,name')+r'''        } else if (line[0]=='>') {
            r=PQexec(c,line+1);
            check(c,r);
            if (PQntuples(r)!=1 || PQnfields(r)!=1 || PQgetisnull(r,0,0)) return 8;
            puts(PQgetvalue(r,0,0));
        } else {
            r=PQexec(c,line);
            check(c,r);
        }
        PQclear(r);
    }
    PQfinish(c);
    return 0;
}
'''
def fingerprint():return hashlib.sha256(CODE.encode()).hexdigest()

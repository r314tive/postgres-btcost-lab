"""Time the wide SQL with two or three supplied parameters, verify id."""
import hashlib
if __package__:from . import reuse_pq as orig
else:import reuse_pq as orig
assert orig.fingerprint()=='55b338d469a2d68e7164647bb8cbf9fe1714c98d3b40470c2791e3d84b121507'
CODE=orig.CODE[:orig.CODE.index('            char *argv')].replace('line+1,2,NULL','line+1,0,NULL')+r'''            char *argv[4],*sep;
            int n=1, argc=0;
            uint64_t now,spent;
            argv[0]=line+1;
            while ((sep=strchr(argv[argc],'|'))) {
                if (argc>=3) return 8;
                *sep=0;
                argv[++argc]=sep+1;
            }
            if (argc!=2 && argc!=3) return 8;
            now=stamp();
            r=PQexecPrepared(c,"probe",argc,(const char*const*)argv,NULL,NULL,0);
            spent=stamp()-now;
            check(c,r);
            if (PQnfields(r)!=1 || PQftype(r,0)!=20 || PQntuples(r)!=n) return 5;
            if (PQgetisnull(r,0,0) || strcmp(PQgetvalue(r,0,0),argv[argc])) return 6;
'''+orig.CODE[orig.CODE.index('            printf('):]
def fingerprint():return hashlib.sha256(CODE.encode()).hexdigest()

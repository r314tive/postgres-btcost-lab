"""Verify every field of SELECT * FROM acct; keep original libpq timing."""
import hashlib
if __package__:from . import reuse_pq as orig
else:import reuse_pq as orig
assert orig.fingerprint()=='55b338d469a2d68e7164647bb8cbf9fe1714c98d3b40470c2791e3d84b121507'
CODE=orig.CODE[:orig.CODE.index('            if (PQnfields')]+r'''            if (PQnfields(r)!=4 || PQntuples(r)!=n || n!=1) return 5;
            const Oid types[] = {23,25,23,25};
            const char *want[] = {"1",argv[0],argv[1],"x"};
            for (int i=0;i<4;i++)
                if (PQftype(r,i)!=types[i] || PQgetisnull(r,0,i)
                    || strcmp(PQgetvalue(r,0,i),want[i])) return 6;
'''+orig.CODE[orig.CODE.index('            printf('):]
def fingerprint():return hashlib.sha256(CODE.encode()).hexdigest()

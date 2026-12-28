"""Verify the second schema's four fields without changing the query projection."""
import hashlib
if __package__:from . import horizon_pq as pq
else:import horizon_pq as pq
assert pq.fingerprint()=='7e1c5baa31d241cdd31223ba6e62f72ef8f928983124ead83cacf2ee914c0f73'
CODE=pq.CODE.replace('{23,25,23,25}','{23,23,25,25}').replace('argv[0],argv[1],"x"','argv[1],argv[0],"'+'x'*26+'"')
def fingerprint():return hashlib.sha256(CODE.encode()).hexdigest()

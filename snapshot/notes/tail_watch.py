"""Observe a separate named plan per treatment in the same backend across DML."""
import hashlib
if __package__:from . import tail_probe as p
else:import tail_probe as p
def source():
    code=p.source().replace('PG_MODULE_MAGIC;', '#include "utils/guc.h"\nPG_MODULE_MAGIC;')
    return code.replace('    p=FetchPreparedStatement("probe",false);',r'''    {
        char name[64];
        snprintf(name,sizeof(name),"probe%s",GetConfigOptionByName("lab.path",NULL,false));
        p=FetchPreparedStatement(name,false);
    }''')
def fingerprint():return hashlib.sha256(source().encode()).hexdigest()

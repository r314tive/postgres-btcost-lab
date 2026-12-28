"""Static, one-source-file treatment. Use the specified scaled price only."""
import re
if __package__:from . import heap_generation as gen
else:import heap_generation as gen
def patch(raw,diagnostic):
    parts=re.split(r'(?m)(?=^--- a/src/)',diagnostic.decode())
    assert len(parts)==4
    code=gen.apply(raw,parts[1])
    i=code.index('if ((strcmp(application_name, "lab_fit")')
    j=code.index('(BLCKSZ ==',i)
    code=code[:i]+'if ('+code[j:]
    i=code.index('if (strcmp(application_name, "lab_flat")')
    j=code.index('lab_total = total;',i)+len('lab_total = total;')
    code=code[:i]+'lab_total = total * Min(1.0, (k + 1.0) / pages);'+code[j:]
    code=code.replace('#include "utils/guc.h"\n','',1)
    assert 'application_name' not in code
    return gen.hc.diff(raw.decode(),code,'utils/adt/selfuncs.c')

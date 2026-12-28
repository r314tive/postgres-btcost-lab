"""Diagnostic only. Select the nonpriced, sham and priced branches in one backend."""
def patch(blend):
    a=blend.decode()
    def sub(before,after):
        nonlocal a
        assert a.count(before)==1
        a=a.replace(before,after)
    sub('#include "access/nbtree.h"','#include "access/nbtree.h"\n+#include "utils/guc.h"')
    sub('random_page_cost == 4.0 &&','random_page_cost == 4.0 &&\n+\t\t\t\t\tstrcmp(application_name, "lab_off") != 0 &&')
    sub('if (lab_phase > 0.0 && costs.indexSelectivity','if (lab_phase > 0.0 && strcmp(application_name, "lab_dry") != 0 &&\n+\t\tcosts.indexSelectivity')
    for key,val in [('+100,10','+100,11'),('+7754,119','+7755,119'),('+7878,7','+7879,7'),('+7986,44','+7987,45'),('+8373,8','+8375,9')]:
        sub(key+' @@',val+' @@')
    return a.encode()

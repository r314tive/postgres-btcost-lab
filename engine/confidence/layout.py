"""Reproduce the exact size probe, taking declarations from measured patches."""
from pathlib import Path
import re,sys,json
from evidence import require,digest
def source():
    def added(name):
        return '\n'.join(x[1:] for x in Path('patches/'+name+'.patch').read_text().splitlines() if x.startswith('+') and not x.startswith('+++'))
    s=added('kcache')
    old=added('kbound')
    def decl(blob,name):
        return re.search(r'typedef struct '+name+r'\s*\{[^}]*\}\s*'+name+r';',blob,re.S)[0]
    negative=re.search(r'static struct \{[^}]*\} k_negative;',s,re.S)[0]
    return ('''/* Extracted by layout.py from kcache.patch and kbound.patch. */
#include "postgres.h"
#include "access/nbtree.h"
#include "access/relscan.h"
#include "nodes/execnodes.h"
#include "utils/memutils.h"
#undef printf
'''+decl(s,'LabDispatch')+'\n'+decl(old,'KLease').replace('KLease','Single')+'\n'+decl(s,'KLease')+
    '\n'+decl(s,'KSlots')+'\n'+negative+r'''
int main(void)
{
    size_t maxitems=MaxTIDsPerBTreePage;
    size_t hdr=offsetof(IndexScanBatchData,items);
    size_t opaque=MAXALIGN(sizeof(BTBatchData));
    size_t item=sizeof(BatchMatchingItem);
    size_t bytes=opaque+MAXALIGN(hdr+maxitems*item);
    printf("{\"block\":%d,\"maxitems\":%zu,\"base\":%zu,\"bt\":%zu,\"item\":%zu,"
           "\"plain_batch\":%zu,\"single\":%zu,\"four\":%zu,\"entry\":%zu,"
           "\"negative\":%zu,\"wrapper\":%zu,\"custom\":%zu,\"ptr\":%zu,\"scan\":%zu}\n",
           BLCKSZ,maxitems,hdr,opaque,item,bytes,sizeof(Single),sizeof(KSlots),
           sizeof(KLease),sizeof(k_negative),sizeof(LabDispatch),sizeof(CustomScanState),
           sizeof(void *),sizeof(BTScanOpaqueData));
    return 0;
}
''').encode()
def verify():
    code=source()
    require(code==Path('layout.c').read_bytes(),'layout declarations')
    data=json.loads(Path('layout.json').read_bytes())
    require(data['source']==digest(code),'layout hash')
    sizes=data['clean']
    require(sizes['block']==8192 and sizes['ptr']==8,'architecture')
    expected=sizes['bt']+((sizes['base']+sizes['maxitems']*sizes['item']+7)//8)*8
    require(sizes['plain_batch']==expected and sizes['four']>=4*sizes['entry'],'physical layout')
    return sizes
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='generate':Path('layout.c').write_bytes(source())
    else:print(verify())

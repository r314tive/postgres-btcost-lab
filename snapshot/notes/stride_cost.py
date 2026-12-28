"""Short-run scalar pricing. Reuse dense phase pricing unchanged on dense roots."""
import difflib,re
if __package__:from . import stride_am as a,phase_price as p
else:import stride_am as a,phase_price as p
NAMES=['btstrideprice','btstrideblend']
def derive(raw):
    lines=raw.decode().splitlines(True)
    pos=0;out=[]
    for row in p.patch(raw,'btphaseboth').decode().splitlines(True)[2:]:
        if row.startswith('@@'):
            start=int(re.match(r'@@ -(\d+)',row)[1])-1
            assert start>=pos
            out.extend(lines[pos:start]);pos=start
        else:
            assert row[0]in '-+ '
            if row[0]!='+':
                assert row[1:]==lines[pos];pos+=1
            if row[0]!='-':out.append(row[1:])
    return ''.join(out+lines[pos:])
def patch(read,v):
    assert v in NAMES
    raw=read('selfuncs.c')
    code=derive(raw)
    def sub(x,y):
        nonlocal code
        key=x.replace('    ','\t')
        assert code.count(key)==1,key
        code=code.replace(key,y.replace('    ','\t'))
    sub('    int         prev = 0;', '    int         prev = 0;\n    int         shortgaps = 0;')
    sub('adjacent dense leading values and no hidden long gap. No access to',
        'dense numbering of int4 tenants for the gap proxy. No access to')
    sub('if (nil || (visits && ((int64) tenant - prev > 1 || tenant < prev)))',
        'if (nil || (visits && tenant < prev))')
    sub('            prev = tenant;',r'''            if (visits && (int64) tenant - prev > 1)
                shortgaps++;
            prev = tenant;''')
    old='                     (BLCKSZ == 8192 ? 0.0015 : 0.0005) * positions;'
    end=r'''
            /* Fit from short runs, with the same warm cost settings.
             * Every gap >= 2 keeps an active forced walk active.
             * The first transition and physical density are estimates. */
            if (shortgaps > 0)
            {
                double      shortprice = tuples * (BLCKSZ == 8192 ? 0.02855 : 0.00914);
'''
    if v=='btstrideprice':
        end+=r'''
                result = shortgaps == maxoff - 2 ? shortprice : 0;
            }'''
    else:
        end+=r'''                double      part = (double) shortgaps / (maxoff - 2);

                result += part * (shortprice - result);
            }'''
    sub(old,old+'\n'+end)
    path='src/backend/utils/adt/selfuncs.c'
    return ''.join(difflib.unified_diff(raw.decode().splitlines(True),code.splitlines(True),'a/'+path,'b/'+path)).encode()+a.patch(read('nbtreadpage.c'))

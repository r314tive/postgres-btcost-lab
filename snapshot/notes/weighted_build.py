"""Local experiment with bounded relative service even on stale predictions."""
from pathlib import Path
import hint_build as g
from slice_build import sub
def tweak(src):
    src=g.tweak(src)
    src=sub(src,'mode>4','mode>116')
    src=sub(src,'int64 key_id=mode==1 ? 0 : target;',r'''int64 key_id=target;
    int64 weight=1;
    int64 delta[2]={0,0};''')
    src=sub(src,'mode==4 &&','mode>100 &&')
    src=sub(src,'first=(int)Min(h->work+1,mode==3 ? 32 : PG_INT32_MAX);',r'''weight=mode>100 ? mode-100 : mode;
            if (weight<1 || weight>16)
                elog(ERROR,"bad weight");
            first=(int)weight;''')
    src=sub(src,'(init ? first : spent[1-j] + step - spent[j])',
            '((j == last.chosen ? weight*(spent[1-j]+1) : spent[1-j]/weight) - spent[j])')
    src=sub(src,'    bool init=true;','')
    src=sub(src,'        init = false;',r'''        delta[j]=Max(delta[j],used_buffers()-s->start-s->limit);''')
    src=sub(src,'int64 work[2], matches;', 'int64 work[2], matches, delta[2];')
    src=sub(src,'    last.winning=side;',r'''    last.delta[0]=delta[0];
    last.delta[1]=delta[1];
    last.winning=side;''')
    src=sub(src,'%ld,%ld,%ld]",last.hit','%ld,%ld,%ld,%ld,%ld]",last.hit')
    src=sub(src,'(long)last.matches);','(long)last.matches,(long)last.delta[0],(long)last.delta[1]);')
    return src.replace('bt_last_hint','bt_last_weight').replace('bt_hint','bt_weight')
def build(b):
    s=Path(g.__file__).read_text()
    s=s[s.index('def build(block):'):s.index("if __name__==")].replace('bt_hint.so','bt_weight.so')
    env=dict(vars(g),tweak=tweak)
    exec(s,env)
    env['build'](b)
if __name__=='__main__':
    for b in (8,32):build(b)

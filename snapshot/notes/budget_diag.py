"""Preserve rank discrepancy in the initial fill with unqualified ORDER BY."""
import sys
if __package__:from . import budget_fresh as f,triallab as t
else:import budget_fresh as f,triallab as t
NAMES=['base']
def jobs():
    tag,q=next(f.jobs())
    yield tag,dict(q,order=NAMES)
def render(q):
    setup=f.load(q).replace('FROM numbered ORDER BY numbered.i;', 'FROM numbered ORDER BY i;')
    sql=setup[setup.index('WITH expected'):setup.index('SELECT 1 / (bool_and(m=')]+"""
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'ranks', (SELECT json_agg(row_to_json(c)) FROM (SELECT * FROM expected LEFT JOIN observed USING(grp))c),
   'tids', (SELECT json_agg(json_build_array(rtrim(a,'x'),id,ctid))FROM t WHERE id=12345))));
"""
    return setup[:setup.index('WITH expected')],sql,[['rank']]
def cases():yield from t.cases('budget_diag',jobs,render)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:print(next(cases())[1]['parts'])

"""Extension for the laboratory guest. Import from its isolated home only."""
import versions_sweep
original=versions_sweep.render
def distributed(p):
    s=original(p)
    if "probe_rpc" in p:
        assert 1.0 <= p["probe_rpc"] <= 4.0 and p['rpc']==4
        assert s.count("SET random_page_cost = 4;")==1
        s=s.replace("SET random_page_cost = 4;",f"SET random_page_cost = {p['probe_rpc']};")
    k=p.get("fanout")
    if k is None:return s
    assert type(k) is int and 1<=k<p['n'] and p['n']==2000
    assert p["updates"]>=k
    # Slot 0 goes to key 7. Other slots use 1..6 and 9..2000.
    # Account 8 is not changed. The new version is always 2000+i.
    old="""        UPDATE acct SET ver = 2000 + i"""
    new=f"""        previous_ver := CASE
            WHEN i > {k} THEN 2000 + i - {k}
            WHEN i = 1 THEN 7
            WHEN i <= 7 THEN i - 1
            ELSE i + 1 END;
{old}"""
    if p.get("concentrated"):
        # Preserve the last complete pass, including its initial offset.
        # All final code, ver values and their order match the uniform case.
        assert k==1999 and p['updates']==11960
        cut=p['updates']-k
        key=p.get('focus_key',7)
        assert 1<=key<=2000 and key!=8
        slot=0 if key==7 else key if key<7 else key-2
        new=f"""        previous_ver := CASE
            WHEN i = 1 THEN {key}
            WHEN i <= {cut} THEN 2000 + i - 1
            WHEN (i-1) % {k} = {slot} THEN 2000 + {cut}
            WHEN (i-1) % {k} <= 6 THEN (i-1) % {k}
            ELSE (i-1) % {k} + 2 END;
{old}"""
        if key!=7:
            new=new.replace('            WHEN (i-1) % 1999 <= 6','            WHEN (i-1) % 1999 = 0 THEN 7\n            WHEN (i-1) % 1999 <= 6')
    assert s.count(old)==1
    s=s.replace(old,new)
    if p.get("verify_rows"):
        assert k==1999 and p['updates']==11960 and p.get('concentrated')
        # Compare every live tuple with the prescribed final cycle in both
        # directions. This statement fails on any mismatch before probing.
        check="""WITH slots AS (
    SELECT j, CASE WHEN j=7 THEN 0 WHEN j<7 THEN j ELSE j-2 END AS slot
    FROM generate_series(1,2000) AS g(j)
), expected AS (
    SELECT 1 AS tenant, 'account-code-with-long-name-' || lpad(j::text,40,'0') AS code,
           CASE WHEN j=8 THEN 8 ELSE 2001+slot+1999*((11959-slot)/1999) END AS ver, 'x' AS pad
    FROM slots
), discrepancies AS (
    (TABLE acct EXCEPT ALL TABLE expected)
    UNION ALL
    (TABLE expected EXCEPT ALL TABLE acct)
)
SELECT 1/((count(*)=0)::int) FROM discrepancies;
"""
        s=s.replace("SET random_page_cost",check+"SET random_page_cost")
    current=2000+p['updates']
    expected=2001+k*((p['updates']-1)//k)
    assert s.count(f"', {current})")==3
    return s.replace(f"', {current})",f"', {expected})")
if __name__=='__main__':
    versions_sweep.render=distributed
    import guest

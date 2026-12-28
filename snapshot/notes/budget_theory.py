"""One irreversible restart. Offline verification on prefix_adapt / prefix_choice only.
Run python -B notes/budget_theory.py from work/next. No server, no fitting on newer experiments.
"""
from collections import Counter, defaultdict
from fractions import Fraction as Q
import gzip
import json
from math import ceil, sqrt
from pathlib import Path
from statistics import median

E = Path(__file__).resolve().parents[1] / "evidence"
SERIES = {8: (1, 47, 78, 111), 32: (1, 17, 32, 47)}
ACTIONS = ("native", "adaptive", "id")


def read(name):
    with gzip.open(E / (name + ".json.gz")) as f:
        return json.load(f)


def buf(d):
    return sum(d[s+" "+op+" Blocks"] for s in ("Shared", "Local") for op in ("Hit", "Read"))


def nodes(d):
    yield d
    for b in d.get("Plans", []):
        yield from nodes(b)


def measured():
    totals = defaultdict(Counter)
    for b, ks in SERIES.items():
        for k in ks:
            x = read(f"prefix_adapt-alias-b{b}-k{k}")
            N = x["params"]["p"]["n"]
            M = N - N//4 - 1
            by = {}
            for part in x["parts"]:
                build = part["v"]
                assert build in ("base", "btmiss")
                cat, costs = {}, {}
                for (hot, action, _), doc in zip(x["labels"], part["plans"], strict=True):
                    root = doc["Plan"]
                    if action == "catalog":
                        cat[hot] = root
                        assert root["matches"] == (M if hot else 1)
                        continue
                    assert root["Actual Rows"] == 1
                    assert costs.setdefault((hot, action), buf(root)) == buf(root)
                    if action == "adaptive":
                        ns = list(nodes(root))
                        limit, = [z for z in ns if z["Node Type"] == "Limit"]
                        assert limit["Actual Rows"] == 1+hot
                        retry, = [z for z in ns if z.get("Index Name") == "t_by_id"]
                        assert retry["Actual Loops"] == hot
                        assert buf(root) == buf(limit) + buf(retry)
                        if build == "base":
                            assert limit["Plans"][0]["Index Name"] == "t_a"
                        if (build, b, k, hot) == ("btmiss", 8, 47, 1):
                            bm, = [z for z in ns if z["Node Type"] == "Bitmap Index Scan"]
                            assert bm["Actual Rows"] == M and buf(limit) == 50
                assert cat[0]["stats"] == cat[1]["stats"] and cat[0]["files"] == cat[1]["files"]
                for (_, action), value in costs.items():
                    totals[build][action] += value
                by[build] = costs
            cost = by["base"]
            r, I, H = cost[0,"native"], cost[0,"id"], cost[1,"native"]
            assert I == cost[1,"id"]
            assert cost[0,"adaptive"] == r and cost[1,"adaptive"] == I+r
            yield b, k, N, M, r, H, I
    assert [totals["base"][k] for k in ACTIONS] == [21876,488,848]
    assert totals["btmiss"]["adaptive"] == 635
    print("B totals", dict(totals))


def client():
    data = defaultdict(list)
    for b, ks in SERIES.items():
        for k in ks:
            for hot in (0,1):
                tag = f"prefix_choice-alias-b{b}-k{k}-g{hot}"
                x = read(tag)
                for part in x["parts"]:
                    for (mode, action, rep, key, n), doc in zip(x["labels"], part["plans"], strict=True):
                        u = doc["Plan"]
                        if key == "check":
                            assert u["C"] + u["G"] == n == 10
                            continue
                        assert u["n"] == n and n == int(key == "probe")
                        if rep >= 0:
                            data[part["v"],mode,b,k,hot,key,action].append(u["ns"])
    assert sum(map(len,data.values())) == 28800 and all(len(v)==50 for v in data.values())
    for mode in ("custom", "generic", "auto"):
        for which in ("single", "heavy", "absent", "all"):
            rows = []
            for b, ks in SERIES.items():
                for k in ks:
                    for hot in (0,1):
                        for key in ("probe","absent"):
                            group = ("heavy" if hot else "single") if key=="probe" else "absent"
                            if which not in (group,"all"):
                                continue
                            rows.append([median(data["base",mode,b,k,hot,key,j])/1000 for j in ACTIONS])
            print(mode, which, [round(sum(col),2) for col in zip(*rows)],
                  [round(max(x[j]/min(x) for x in rows),4) for j in range(3)])

def risk(t, A, P, I, h=0, J=None, done=False):
    """A[0..M] monotone. P[t] paid before giving up, J full continuation price.
    t=0 means immediate I, t=M+1 means pure A, without adaptive overhead.
    done=True gives a FREE final certificate at m=t, unlike the actual SQL.
    """
    if t == 0:
        return max(1, Q(I, A[0]))
    if t == len(A):
        return max(1, Q(A[-1], I))
    J = I if J is None else J
    j = t + int(done)
    answer = max(1 + Q(h, A[0]), Q(A[j-1]+h, I))
    if j < len(A):
        answer = max(answer, Q(P[t]+J+h, min(I, A[j])))
    return answer


def exhaustive():
    """Verify all deterministic edge cases by direct enumeration of m."""
    cases = 0
    for A in ([2,3,4,5,6], [3,3,4,7,9], [5,8,8,8,19]):
        for extra in (0,1,3):
            P = [x-extra if x>extra else 1 for x in A]
            for I in (1,3,4,9,13):
                for J in (1,I,I+3):
                    for h in (0,2):
                        for done in (False, True):
                            for t in range(len(A)+1):
                                def charge(m):
                                    if not t:
                                        return I
                                    if t == len(A):
                                        return A[m]
                                    return h + (A[m] if m < t + int(done) else P[t]+J)
                                brute = max(Q(charge(m), min(I, a)) for m,a in enumerate(A))
                                assert brute == risk(t, A, P, I, h, J, done)
                                cases += 1
    print("deterministic cross-checks",cases)



def finite_game(X, I):
    """Primal and dual witnesses. X is the full monotone cost vector at 0..M.
    A nonterminal threshold j pays X[j]+I at m>=j. No extra EOF or adaptive costs.
    """
    assert 0 < X[0] < I < X[-1]
    n = next(j for j in range(1,len(X)) if X[j]>=I or X[j]+I>=X[-1])
    delta = [0]+[X[j]-X[j-1] for j in range(1,n)]
    C = [I]+[v+I for v in X[1:n]]+[min(X[-1],X[n]+I)]
    last = len(X) if C[-1]==X[-1] else n
    K = Q(I, I-X[0])
    for j in range(1,n):
        K *= 1 + Q(delta[j], I)
    eps = Q(I-X[n-1], C[-1]-X[n-1])
    R = K/(K-1+eps)
    p = [(R-1)*Q(X[0], I-X[0])]
    F = p[0]
    cost = X[0]+p[0]*(I-X[0])
    assert cost == R*X[0]
    for j in range(1,n):
        p.append(Q(delta[j], I)*(R-1+F))
        cost += delta[j]*(1-F)+I*p[-1]
        assert cost == R*X[j]
        F += p[-1]
    p.append(1-F)
    assert p[-1] == R*eps and min(p) >= 0 and sum(p) == 1
    assert sum(a*v for a,v in zip(p,C)) == R*I
    # Adversarial distribution proportional to z_j*min(I,X[j]) on 0..n-1 and M.
    z = [Q(0)]*n+[Q(1)]
    tail = z[-1]
    for j in range(n-1,-1,-1):
        z[j] = Q(C[j+1]-C[j], I if j else I-X[0])*tail
        tail += z[j]
    assert min(z) >= 0
    normal = sum(z[j]*X[j] for j in range(n))+z[n]*I
    lhs, rhs = Q(0), sum(z)
    assert I*rhs/normal == R
    for j in range(1,n+1):
        lhs += z[j-1]*X[j-1]
        rhs -= z[j-1]
        assert (lhs + C[j]*rhs)/normal == R
    return R, p, list(range(n))+[last], z, list(range(n))+[len(X)-1]


def verify_games():
    from itertools import combinations_with_replacement
    cases = 0
    for A in combinations_with_replacement(range(1,8),5):
        for I in range(A[0]+1,A[-1]):
            R,p,actions,z,scenarios = finite_game(A,I)
            def price(t,m):
                return I if t==0 else A[m] if m<t else A[t]+I
            primal = max(sum(x*price(t,m) for t,x in zip(actions,p))/min(a,I)
                         for m,a in enumerate(A))
            scale = sum(x*min(I,A[m]) for x,m in zip(z,scenarios))
            dual = min(sum(x*price(t,m) for m,x in zip(scenarios,z))/scale
                       for t in range(len(A)+1))
            assert primal == dual == R
            cases += 1
    print("finite games",cases)

def online(a,I,D,h=0,s=0):
    """Unknown step, observed cumulative work, zero extra EOF cost."""
    t = (sqrt((D+s+h)**2+4*I*(I+s+h))-(D+s+h))/2
    v = min(max(1,I/a), max(1+h/a, 1+(I+s+h)/t))
    if a<I:
        from math import exp
        u = 1-a/I
        ratio = 1/(1-u*exp(-u))
        p0 = (ratio-1)*a/(I-a)
        print("online a I step",a,I,D, "cut",t, "det",v, "continuous",ratio,
              "random bounded",ratio + D*(1-p0)/I)


def grid(N,M,r,H,b):
    # Example interpolation between the observations. x[0] is assumed, not measured.
    capacity = 3 if b==8 else 13
    offset = (N//4) % capacity
    starts = r-1
    def heap(j):
        return (offset+j+capacity-1)//capacity
    residual = H-starts-heap(M)
    X = [starts]+[starts+heap(j)+residual*(j-1)//(M-1) for j in range(1,M+1)]
    assert 0 <= residual and X[1] == X[2] == r and X[-1] == H
    assert all(l <= r for l,r in zip(X,X[1:]))
    return X,offset,residual


def report(rows):
    for b,k,N,M,r,H,I in rows:
        X,u,d = grid(N,M,r,H,b)
        R,p,actions,_,_ = finite_game(X,I)
        n = actions[-1]
        costs = [risk(j,X,X,I) for j in range(len(X)+1)]
        opt = min(costs)
        js = [t for t,val in enumerate(costs) if t and val==opt]
        assert js[0] == n
        closed = min(risk(t,X,X,I,done=True) for t in range(len(X)+1))
        print("model", b,k,"offset",u,"extra",d,"R(2) measured pair",float(1+Q(r,I)),
              "all",float(costs[2]),"immediate",float(costs[0]),
              "t",js[0],js[-1],"R",float(opt),"cert",float(closed),
              "random",float(R),"p0",float(p[0]))
        if (b,k)==(8,47):
            for inc in (1,2,8,50):
                online(X[0],I,inc)
            print("on two known endpoints, max common overhead", (I-r)*(H-r-I)/(H-r))
    for b in SERIES:
        block = [row for row in rows if row[0]==b]
        L,U = min(r[-1] for r in block),max(r[-1] for r in block)
        _,_,N,M,r,H,_ = block[0]
        X,_,_ = grid(N,M,r,H,b)
        vals = [max(risk(t,X,X,I) for I in (L,U)) for t in range(len(X)+1)]
        v = min(vals)
        jj = [t for t,w in enumerate(vals) if w==v]
        print("uncertain I",b,L,U,sqrt(L*U),X[jj[0]],jj[0],jj[-1],float(v))



def forecast():
    # Use only the public generator constants. No reading of any budget evidence.
    import ast
    path = Path(__file__).with_name("budget_fresh.py")
    syntax = ast.parse(path.read_text(encoding="utf-8-sig"))
    matrix, = [ast.literal_eval(s.value) for s in syntax.body
               if isinstance(s, ast.Assign) and getattr(s.targets[0], "id", None) == "DESIGN"]
    assert len(matrix)==10
    for b,N,d,k,edge,mid,layout,pattern in matrix:
        sizes = dict(single=1,pair=2,edge=edge,mid=mid,bulk=N-N//4-3-edge-mid)
        q,a = (3,4) if b == 8 else (13,2)
        positions = sorted(((j*N//m if layout == "stripe" else 0),grp,j)
                           for grp,m in sizes.items() for j in range(m))
        assert len(positions) == N-N//4
        pages = defaultdict(list)
        for pos,(_,grp,_) in enumerate(positions, N//4):
            pages[grp].append(pos//q)
        assert all(len(pages[g])==m for g,m in sizes.items())
        def cost(g,m):
            trace = pages[g][:m]
            return a + len(set(trace))
        x = cost("pair",2)
        y = cost("edge",2)
        z = cost("edge",edge)
        print("forecast", b,k,layout,edge,"pair",x,"edge P2 A I-break",y,z,z-y)


if __name__ == "__main__":
    forecast()
    verify_games()
    exhaustive()
    report(list(measured()))
    client()

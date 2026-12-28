import sys, warnings, time, signal; warnings.filterwarnings("ignore"); sys.path.insert(0,".")
import numpy as np, sympy as sp
import engine.router
from engine.pro_common import P, run_solver, InputError, x
from engine.pro_calculus import domain_full
from mixed_functions import MIXED, real_eval
class TO(Exception): pass
def h(*a): raise TO()
signal.signal(signal.SIGALRM,h)
pts=[round(v,4)+0.00037 for v in np.linspace(-6,6,161)]
bad_dom=[]; bad_der=[]; fails=[]
for txt in MIXED:
    signal.alarm(25)
    try:
        f=P(txt); fu=P(txt,evaluate=False)
        D,_=domain_full(txt,f)
        mism=[v for v in pts if (real_eval(fu,v) is not None) != bool(D.contains(sp.Float(v)))]
        if mism: bad_dom.append((txt,str(D)[:60],mism[:3]))
        df=sp.lambdify(x,sp.diff(f,x),"math"); worst=0
        for v in pts:
            a,b,c0=real_eval(fu,v-1e-6),real_eval(fu,v+1e-6),real_eval(fu,v)
            if None in (a,b,c0) or max(abs(a),abs(b))>1e100: continue
            num=(b-a)/2e-6
            try: ex=float(df(v))
            except Exception: continue
            if abs(num)<1e8 and abs(ex-num)>1e-3*(1+abs(num)): worst=max(worst,abs(ex-num))
        if worst: bad_der.append((txt,worst))
        for sid,params in (("function_study",{"f":txt}),("derivative",{"f":txt,"at":""}),("domain",{"f":txt})):
            try: run_solver(sid,params)
            except InputError as e: fails.append((txt,sid,str(e)[:70]))
    except TO: fails.append((txt,"*","TIMEOUT"))
    except Exception as e: fails.append((txt,"*",type(e).__name__+": "+str(e)[:70]))
    finally: signal.alarm(0)
print(f"{len(MIXED)} fonctions | domaine ≠ oracle: {len(bad_dom)} | dérivée ≠ numérique: {len(bad_der)} | échecs: {len(fails)}")
for b in bad_dom+bad_der+fails: print(" ✗",b)

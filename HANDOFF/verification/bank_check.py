import sys, warnings; warnings.filterwarnings("ignore"); sys.path.insert(0,".")
from engine.router import quick_solve
from exercise_bank import BANK
bad=[]
for text, sid_exp, frag in BANK:
    try: sid, c = quick_solve(text)
    except Exception as e: bad.append((text,"ERREUR "+str(e)[:70])); continue
    blob=" ".join((s.result_latex or "")+" "+s.title for s in c.steps)
    if sid!=sid_exp: bad.append((text,"MAUVAIS SOLVEUR → "+sid)); continue
    if frag and frag not in blob: bad.append((text,"RÉPONSE ≠ attendue, manque : "+frag))
print(f"{len(BANK)-len(bad)}/{len(BANK)} corrects (bon solveur ET bonne réponse)")
for b in bad: print(" ✗",b[0][:70],"|",b[1])

"""Audit de couverture : ~130 énoncés réels, par famille. Affiche ce que le moteur LOCAL (hors ligne) sait faire
et ce qui doit passer par l'assistant en ligne. Usage : python audit_coverage.py [--json]"""
import concurrent.futures as cf
import json
import sys

sys.path.insert(0, ".")
from engine.router import quick_solve  # noqa: E402

CASES = {
 "Calcul numérique": ["calculer 3/4 + 5/6", "2+3*4", "calculer sqrt(50)+sqrt(18)", "(2/3)^2*9/4", "sin(pi/3)+cos(pi/6)", "calculer 12!/(10!*2!)", "ln(e^3)+log(1)", "pgcd de 84 et 36", "convertir 255 en base 2", "factoriser 360"],
 "Algèbre": ["développer (2x-3)(x+4)", "développer et réduire (x+2)(x^2-x+3)-2(x-1)^2", "factoriser x^2-5x+6", "factoriser 4x^2-9", "factoriser 2x^3-3x^2-11x+6", "simplifier (x^2-4)/(x^2+x-6)", "simplifier ln(x)+ln(x^2)-3ln(x)", "simplifier sin(x)^2+cos(x)^2", "décomposer en éléments simples 1/(x(x+1))"],
 "Équations": ["résoudre 5x-3=2x+9", "résoudre 2x²-3x+1=0", "résoudre x^3-6x^2+11x-6=0", "résoudre x^4-5x^2+4=0", "résoudre sqrt(x+1)=x-1", "résoudre sqrt(x-1)+sqrt(x+2)=3", "résoudre |x-3|=5", "résoudre |x-1|+|x+2|=5", "résoudre x/(x-1)+2/(x+1)=1", "résoudre 2^x=8", "résoudre 2^x+2^(x+1)=12", "résoudre e^(2x)-3e^x+2=0", "résoudre ln(x)+ln(x-1)=ln(6)", "résoudre ln(x)^2-3ln(x)+2=0", "résoudre log(x-5)=1", "exp[log(x-5)] + 2x = 7", "résoudre cos(x)=1/2", "résoudre sin(x)=1/2 dans [0;pi]", "résoudre cos(x)=sin(x) sur [0;2pi]", "résoudre 2cos(x)^2-cos(x)-1=0", "résoudre tan(x)=1", "résoudre x^2+1=0", "résoudre e^x=-2"],
 "Inéquations": ["résoudre 2x-3>5", "résoudre x^2-3x+2<0", "résoudre (x+1)/(x-2)>=3", "résoudre (x-1)(x+2)(x-3)<0", "résoudre |x-2|<=3", "résoudre ln(x)>1", "résoudre exp(log(x-5)) < 2", "résoudre sqrt(x+1)<x-1", "résoudre e^x>2"],
 "Systèmes": ["2x+y=5 ; x-y=1", "résoudre le système 2x+3y=7 et x-y=1", "x^2+y^2=25 ; x+y=7", "x+y+z=6 ; x-y=0 ; y+z=5"],
 "Fonctions / analyse": ["f(x)=x^3-3x+2", "étudier la fonction f(x)=exp(x)/x", "f(x)=exp[log(x-5)]+x", "domaine de ln(x-5)+sqrt(10-x)", "dérivée de x^2*exp(x)", "dérivée de sin²x", "dérivée de ln(sin(x)^2+1)", "dérivée de x^x", "dérivée de exp[ln(x-5)]+x^2", "limite de ln(x)/x en +oo", "limite de (x^2-1)/(x-1) en 1", "lim x->0 sin(x)/x", "limite de (1+1/x)^x en +oo", "primitive de x*sin(x)", "intégrale de 1/x de 1 à e", "∫ x e^x dx", "intégrale de exp(-x^2) de 0 à oo", "tangente à x^2 en 1", "développement limité de exp(x) ordre 4 en 0"],
 "Suites / sommes": ["u(n+1)=2u(n)+1, u0=3", "u(n+1)=u(n)+3, u0=2", "somme de k=1 à n de k^2", "somme de k=0 à oo de (1/2)^k", "somme de k=1 à oo de 1/k"],
 "Complexes": ["z=3+4i module", "module et argument de 1+i", "forme exponentielle de -2*sqrt(3)+2i", "résoudre z^2+2z+5=0"],
 "Algèbre linéaire": ["déterminant de [[1,2],[3,4]]", "inverse de [[2,1],[1,1]]"],
 "Géométrie": ["A(1;2) B(3;5) distance AB", "A(1;2) B(3;5) C(0;4) aire du triangle ABC", "droite (AB) avec A(1;2) B(3;8)"],
 "Statistiques / proba": ["moyenne de 3;5;7;9", "médiane de 2;4;4;7;9", "B(10;1/3) P(X=4)", "loi binomiale n=5 p=0.5 k=2"],
 "Équa. diff.": ["y' = 2y", "résoudre y''+y=0", "y'+2y=4, y(0)=1"],
 "Hors périmètre local (attendu : assistant en ligne)": ["Un train part de Paris à 8h à 120 km/h, un autre de Lyon à 9h à 90 km/h. Quand se croisent-ils ?", "Montrer que pour tout n, n^3-n est divisible par 6", "Démontrer que racine de 2 est irrationnelle", "Commenter ce texte de Voltaire"],
}


def run(t):
    sid, c = quick_solve(t)
    return sid, c.steps[-1].result_latex


def main():
    rows, bad = [], 0
    total = 0
    for fam, tests in CASES.items():
        ok = 0
        for t in tests:
            total += 1
            try:
                with cf.ThreadPoolExecutor(1) as ex:
                    sid, res = ex.submit(run, t).result(timeout=45)
                ok += 1
                rows.append((fam, t, "OK", sid, res[:70]))
            except Exception as e:  # noqa: BLE001
                rows.append((fam, t, "ÉCHEC", "", f"{type(e).__name__}: {str(e)[:80]}"))
        print(f"{fam:55s} {ok}/{len(tests)}")
    if "--json" in sys.argv:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        for r in rows:
            if r[2] != "OK":
                print("ÉCHEC |", r[0], "|", r[1], "|", r[4])
    solved = sum(1 for r in rows if r[2] == "OK" and not r[0].startswith("Hors"))
    print(f"\nTotal moteur local : {solved} résolus sur {total - len(CASES['Hors périmètre local (attendu : assistant en ligne)'])} énoncés dans le périmètre")


if __name__ == "__main__":
    main()

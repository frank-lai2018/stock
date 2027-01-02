"""形態參數敏感度：預設為右腳不低於左腳（TOL=0），每次只改一個參數。"""
import pandas as pd
import research_lin_neck as n

VARIANTS = [("base", {}), ("RIGHT=2", {"RIGHT": 2}), ("RIGHT=5", {"RIGHT": 5}),
            ("TOL=.03", {"TOL": .03}), ("TOL=.06", {"TOL": .06}),
            ("DROP=.15", {"DROP": .15}), ("DROP=.30", {"DROP": .30}),
            ("HEIGHT=.05", {"HEIGHT": .05}), ("HEIGHT=.15", {"HEIGHT": .15}),
            ("LEFT=5", {"LEFT": 5}), ("LEFT=20", {"LEFT": 20})]

if __name__ == "__main__":
    out = []
    for name, ch in VARIANTS:
        r = n.sensitivity(ch).assign(variant=name)
        print(r.to_string(index=False), flush=True)
        out.append(r)
    pd.concat(out).to_csv(n.OUT / "neck_sensitivity.csv", index=False)

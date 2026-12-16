import json
from pathlib import Path
import cv2

OUTDIR = Path("/Users/fahadalmuhanna/OKComputer/app/match-clips/team_evidence")
summary = json.loads((OUTDIR / "summary.json").read_text())
labels = summary["after"]["persistent_labels"]

def mean_color(path):
    img = cv2.imread(str(path))
    if img is None:
        return None
    b, g, r = img[:, :, 0].mean(), img[:, :, 1].mean(), img[:, :, 2].mean()
    return (r, g, b)

print("track | label   | mean RGB        | independent guess")
print("-" * 62)
correct = 0
total = 0
for tid, lbl in sorted(labels.items(), key=lambda x: int(x[0])):
    name = {1: "RED", 2: "WHITE", None: "UNKNOWN"}[lbl]
    p = OUTDIR / f"track_{tid}_{name}.png"
    if not p.exists():
        continue
    mc = mean_color(p)
    if mc is None:
        continue
    r, g, b = mc
    mx, mn = max(mc), min(mc)
    sat = mx - mn
    if r > 120 and r > g * 1.3 and r > b * 1.3:
        guess = "RED"
    elif r > 170 and g > 170 and b > 170 and sat < 40:
        guess = "WHITE"
    elif g > r and g > b and sat > 25:
        guess = "GREEN/OTHER"
    else:
        guess = "UNCLEAR"
    if name in ("RED", "WHITE"):
        total += 1
        if guess == name:
            correct += 1
    print(f"{tid:>6} | {name:8s} | ({r:5.1f},{g:5.1f},{b:5.1f}) | {guess}")

print("-" * 62)
print(f"RED/WHITE accuracy (independent mean-colour check): {correct}/{total}")

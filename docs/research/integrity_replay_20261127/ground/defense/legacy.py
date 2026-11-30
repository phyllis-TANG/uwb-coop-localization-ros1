"""Recompute source coverage from archived packets, then score against simulation truth."""
import csv
import gzip
import json
import sys
from pathlib import Path

import numpy as np
from ground_inputs import HERE, ROOT, SCENES, archived, generated
sys.path.insert(0, str(HERE.parents[1]/'lunar'))
from replay import run


def trial(seed, scene):
    name = f'{seed}_{scene}'
    obs, receipts = archived(name)
    assert (obs, receipts) == generated(seed, scene)
    nine, selective = [run(obs, method) for method in ('nine_bias_innovation','iterative')]
    path = ROOT/'docs/research/ground_continuous_b/runs'/name/'truth.json.gz'
    with gzip.open(path,'rt') as f:
        truth = np.array(json.load(f))[20::20]
    for robot in range(2):
        left, right = [np.array([float('nan') if out['hpl'][robot] is None else out['hpl'][robot]
                                 for out,*_ in method]) for method in (nine,selective)]
        pe = [np.linalg.norm(np.array([out['xy'][robot] for out,*_ in method])-truth[:,robot],axis=1)
              for method in (nine,selective)]
        yield dict(seed=seed,scene=scene,robot=robot+1,total=len(left),nine=np.isfinite(left).sum(),
                   selective=np.isfinite(right).sum(),common=np.isfinite(left+right).sum(),
                   nine_exceeded=sum(pe[0]>left),selective_exceeded=sum(pe[1]>right))


if __name__=='__main__':
    rows=[row for seed in (2026111901,2026111902) for scene in SCENES for row in trial(seed,scene)]
    with Path(sys.argv[1]).open('w') as f:
        writer=csv.DictWriter(f,rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    for robot in (1,2):
        print(robot,[sum(r[k] for r in rows if r['robot']==robot) for k in
                     ('total','nine','selective','common','nine_exceeded','selective_exceeded')])

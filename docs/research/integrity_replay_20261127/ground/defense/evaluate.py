"""Run frozen ground trials. Keep all intermediate observations and decisions off-repo."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter

import numpy as np
from ground_inputs import HERE, generated

A_SHA = '724a8b7637819b6684569c9b4b8adc2b958a12b4'
PLAN = json.loads((HERE/'protocol.json').read_text())


def evaluate(job):
    seed,scene,checkout,directory = job
    from monitor import Config, Monitor
    obs, receipts = generated(seed, scene)
    packed = json.dumps(obs,allow_nan=False,separators=(',',':')).encode()
    digest = hashlib.sha256(packed).hexdigest()
    results=[]
    for method in PLAN['methods']:
        for risk in (PLAN['primary_risk'], PLAN['sensitivity_risk']):
            cfg=Config(range_sigma=obs['sigma_range'],initial_sigma=obs['sigma_prior'],
                       odom_sigma=obs['sigma_motion'],mode_count=11,phmi=risk,feedback=True,
                       guard=False,common=True,blind=method=='nine',max_augmented=0 if method=='none' else 2)
            monitor=Monitor(obs['anchors'],obs['heights'][0],obs['prior'],cfg)
            ready=0.
            for i,t in enumerate(obs['times_s']):
                start=perf_counter()
                out=monitor.step(t,obs['ranges'][i],obs['increments'][i-1] if i else np.zeros(4),obs['heights'][i])
                ready=max(ready,receipts[i])+(perf_counter()-start)
                results.append(dict(t=t,method=method,risk=risk,ready=ready,status=out['status'],
                                    selected=out['selected'],augmented=out['augmented'],xy=out['xy'],
                                    missing=int(np.count_nonzero(~np.isfinite(obs['ranges'][i]))),hpl=out['hpl']))
    path=directory/(obs['id']+'.json.gz')
    temp=path.with_suffix('.tmp')
    with gzip.open(temp,'wt') as f:
        json.dump(dict(a_sha=A_SHA,input_sha256=digest,obs=obs,receipts=receipts,rows=results),f,allow_nan=False)
    temp.replace(path)
    return obs['id']


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('checkout',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--jobs',type=int,default=1)
    args=p.parse_args()
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=args.checkout,text=True).strip()==A_SHA
    assert not subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=args.checkout)
    sys.path.insert(0,str(args.checkout.resolve()/'docs/research/integrity_replay_20261127/lunar'))
    args.out.mkdir(parents=True,exist_ok=False)
    jobs=[(seed,scene,args.checkout,args.out) for seed in range(PLAN['seed_first'],PLAN['seed_last_inclusive']+1)
          for scene in PLAN['scenes']]
    with ProcessPoolExecutor(args.jobs) as pool:
        for name in pool.map(evaluate,jobs):
            print(name,flush=True)

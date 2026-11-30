"""Independent cross-checks against A's batch entry, old packets and the truth template."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import sys
import numpy as np
from ground_inputs import CARS, HERE, ROOT, SCENES


def main(results,checkout):
    sys.path.insert(0,str(checkout.resolve()/'docs/research/integrity_replay_20261127/lunar'))
    from common_monitor import estimate
    record=json.load(gzip.open(results/'2026112901_peer_step.json.gz'))
    for method in ('none','nine','selective'):
        for risk in (.01,1e-5):
            rows=[r for r in record['rows'] if (r['method'],r['risk'])==(method,risk)]
            for r in estimate(record['obs'],method,'feedback',11,risk):
                expected=rows[r['epoch']]
                robot=r['robot']-1
                assert r['status']==expected['status'] and r['hpl_m']==expected['hpl'][robot]
                assert [r['x_m'],r['y_m']]==expected['xy'][robot]
    sys.path.insert(0,str(ROOT/'tools/two_car_fixed_lag_fgo_v1'))
    import simulate
    template=json.loads(simulate.CONFIG.read_text())
    truth=np.array([[simulate.antenna_xyz(simulate.true_pose(i/20,c,template['models'][c]),template['models'][c])[:2]
                     for c in CARS] for i in range(1280)])
    for seed in (2026111901,2026111902):
        for scene in SCENES:
            path=ROOT/f'docs/research/ground_continuous_b/runs/{seed}_{scene}/truth.json.gz'
            np.testing.assert_array_equal(truth,json.load(gzip.open(path)))
    legacy=list(csv.DictReader((HERE/'legacy.csv').open()))
    for robot in ('1','2'):
        assert [sum(int(r[k]) for r in legacy if r['robot']==robot) for k in
                ('total','nine','selective','common','nine_exceeded','selective_exceeded')]==[504,437,494,432,0,0]
    count=0
    runs=set()
    for path in results.glob('*.json.gz'):
        z=json.load(gzip.open(path))
        for r in z['rows']:
            if r['risk']!=.01 or r['method']!='selective' or r['hpl'][0] is None:
                continue
            if np.linalg.norm(np.array(r['xy'][0])-truth[20*r['t'],0])>r['hpl'][0]:
                count+=1
                runs.add(z['obs']['id'])
    print('R1 selective breaches:',count,'distinct runs:',len(runs),sorted(runs))
    print('Reference trajectory peak sampled speed (m/s):',np.linalg.norm(np.diff(truth,axis=0),axis=2).max(axis=0)*20)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('results',type=Path)
    p.add_argument('checkout',type=Path)
    args=p.parse_args()
    main(args.results,args.checkout)

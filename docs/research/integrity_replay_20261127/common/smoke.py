"""Paired deterministic small-sample integration study; outputs all requested epochs."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lunar'))
from common_monitor import estimate, write_csv


def fixture():
    rng = np.random.default_rng(0)
    t = np.arange(32.)
    anchors = np.array([[0,0,.5],[8,0,.5],[8,8,1.],[0,8,1.]])
    xy = np.stack((np.column_stack((2+.07*t, 2+.02*t)),
                   np.column_stack((5-.03*t, 4+.04*t))), axis=1)
    h = np.full((len(t),2), .3)
    xyz = np.dstack((xy,h))
    ranges = np.column_stack((np.linalg.norm(xyz[:,:,None]-anchors,axis=3).reshape(-1,8),
                              np.linalg.norm(xyz[:,1]-xyz[:,0],axis=1)))
    ranges += rng.normal(0,.04,ranges.shape)
    odo = np.diff(xy,axis=0) + rng.normal(0,.03,(len(t)-1,2,2))
    obs = dict(times_s=t.tolist(), anchors=anchors.tolist(), heights=h.tolist(),
               increments=odo.tolist(), prior=(xy[0]+rng.normal(0,.2,(2,2))).tolist(),
               sigma_range=.04, sigma_motion=.03, sigma_prior=.2)
    for case in ('nominal','peer','group'):
        r = ranges.copy()
        if case != 'nominal':
            links = [8] if case=='peer' else [0,1,2,3]
            r[8:16,links] += .8
            r[17:19,0] = np.nan
            r[19:22] = np.nan
        yield dict(obs,id=case,ranges=[[float(v) if np.isfinite(v) else None for v in row]
                                      for row in r]), xy


def main(out):
    out.mkdir(exist_ok=True,parents=True)
    configs = [(m,'feedback',k,p) for m in ('none','nine','selective')
               for k in (9,11) for p in (.01,1e-5)]
    configs += [(m,'odom',11,.01) for m in ('legacy_guard','legacy_eq6','historical_nine','selective')]
    all_rows = []
    manifest = {}
    for obs, truth in fixture():
        data = json.dumps(obs,allow_nan=False).encode()
        manifest[obs['id']] = hashlib.sha256(data).hexdigest()
        (out/(obs['id']+'.json.gz')).write_bytes(gzip.compress(data,mtime=0))
        rows = [r for cfg in configs for r in estimate(obs,*cfg)]
        assert len(rows)==len(configs)*len(truth)*2
        for r in rows:
            robot, epoch = r['robot']-1,r['epoch']
            r['pe_m'] = np.linalg.norm(truth[epoch,robot]-[r['x_m'],r['y_m']])
            r['exceeded'] = r['issued'] and r['pe_m'] > r['hpl_m']
            assert r['issued']==(r['status']=='accepted')
        old = [r for r in rows if r['method']=='legacy_guard']
        plain = [r for r in rows if r['method']=='legacy_eq6']
        for a,b in zip(old,plain):
            for field in ('epoch','robot','pe_m','status','x_m','y_m'):
                assert a[field]==b[field]
            if a['issued']:
                assert a['hpl_m']>=b['hpl_m']
        for r in rows:
            if obs['id']!='nominal' and 19<=r['epoch']<22:
                assert not r['issued']
        all_rows.extend(rows)
    (out/'input_sha256.json').write_text(json.dumps(manifest,indent=2)+'\n')
    write_csv(out/'epochs.csv',all_rows)
    groups = defaultdict(list)
    for r in all_rows:
        groups[tuple(r[k] for k in ('run','method','prior','modes','risk','robot'))].append(r)
    table = []
    for key, rows in groups.items():
        issued = [r for r in rows if r['issued']]
        statuses = Counter(r['status'] for r in rows)
        row = dict(zip(('run','method','prior','modes','risk','robot'),key))
        row.update(requested=len(rows),issued=len(issued),paused=len(rows)-len(issued),
                   exceeded=sum(r['exceeded'] for r in rows),missing_epochs=sum(r['missing_links']>0 for r in rows),
                   missing_links=sum(r['missing_links'] for r in rows),
                   alert_1m=sum(r['hpl_m']>1. for r in issued),
                   alert_10cm=sum(r['hpl_m']>.1 for r in issued))
        for status in ('ss_alert','numerical_alert','weak_geometry','no_current_ranges',
                       'incomplete_nine_ranges','innovation_rejected'):
            row[status]=statuses[status]
        assert sum(row[s] for s in statuses if s!='accepted')==row['paused']
        for field in ('pe_m','hpl_m'):
            row['median_'+field] = np.median([r[field] for r in issued]) if issued else None
        table.append(row)
    write_csv(out/'summary.csv', table)
    paired = []
    methods = ('none','nine','selective')
    for robot in (1,2):
        for modes in (9,11):
            for risk in (.01,1e-5):
                matched = {m: {(r['run'],r['epoch']):r for r in all_rows if
                               (r['method'],r['robot'],r['modes'],r['risk'],r['prior'],r['issued'])
                               ==(m,robot,modes,risk,'feedback',True)} for m in methods}
                keys = sorted(set.intersection(*(set(d) for d in matched.values())))
                for method in methods:
                    records = [matched[method][key] for key in keys]
                    paired.append(dict(robot=robot,modes=modes,risk=risk,method=method,
                                       requested=sum(len(v) for k,v in groups.items()
                                                     if k[1:]==(method,'feedback',modes,risk,robot)),
                                       jointly_issued=len(keys),
                                       median_pe_m=np.median([r['pe_m'] for r in records]) if keys else None,
                                       median_hpl_m=np.median([r['hpl_m'] for r in records]) if keys else None))
    write_csv(out/'paired.csv',paired)
    fig, axes = plt.subplots(2,2,figsize=(10,6),sharex=True)
    for robot, (left,right) in enumerate(axes,1):
        for method in ('none','nine','selective','legacy_guard','legacy_eq6'):
            rows = [r for r in all_rows if r['run']=='peer' and r['robot']==robot and
                    r['method']==method and r['modes']==11 and r['risk']==.01 and
                    (r['prior']=='feedback' or method.startswith('legacy'))]
            ax = right if method.startswith('legacy') else left
            ax.plot([r['time_s'] for r in rows],[r['hpl_m'] for r in rows],'.-',label=method)
        for ax in (left,right):
            ax.axvspan(8,15,color='orange',alpha=.14)
            ax.axvspan(19,21,color='grey',alpha=.2)
            ax.set_ylabel(f'R{robot} HPL (m)')
            ax.legend(fontsize=8)
    axes[0,0].set_title('Common estimator / boundary prior')
    axes[0,1].set_title('Guard ablation / odometry prior')
    for ax in axes[1]: ax.set_xlabel('Source time (s)')
    fig.tight_layout()
    fig.savefig(out/'peer.png',dpi=130)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    main(parser.parse_args().out)

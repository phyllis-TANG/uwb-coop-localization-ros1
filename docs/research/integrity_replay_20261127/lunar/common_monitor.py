"""Shared source-epoch runner. Input is the replay observation contract, with no reference."""
import argparse
import csv
from pathlib import Path

import numpy as np

from monitor import Config, Monitor
from replay import OBS_FIELDS, open_json, run


METHODS = ('none', 'nine', 'selective', 'legacy_guard', 'legacy_eq6', 'historical_nine')


def estimate(obs, method='selective', prior='feedback', modes=11, risk=.01):
    if set(obs) != OBS_FIELDS:
        raise ValueError('Expected exactly the causal observation fields in replay.OBS_FIELDS')
    ts = np.asarray(obs['times_s'], dtype=float)
    if len(ts) < 2 or ts[1] <= ts[0]:
        raise ValueError('Need at least two increasing timestamps to interpret sigma_motion')
    if method not in METHODS or prior not in ('feedback', 'odom'):
        raise ValueError('Unknown method or prior')
    if method.startswith('legacy') or method == 'historical_nine':
        if (prior, modes, risk) != ('odom', 11, .01):
            raise ValueError('Archived comparisons use odom, 11 modes and risk 0.01')
    # sigma_motion is the per-increment SD on this regular source clock.
    np.testing.assert_allclose(np.diff(ts), ts[1]-ts[0], rtol=1e-10, atol=1e-12)
    if method == 'historical_nine':
        sequence = [entry[0] for entry in run(obs, 'nine_bias_innovation')]
    else:
        cfg = Config(range_sigma=obs['sigma_range'], initial_sigma=obs['sigma_prior'],
                     odom_sigma=obs['sigma_motion']/np.sqrt(ts[1]-ts[0]),
                     mode_count=modes, phmi=risk, feedback=prior=='feedback',
                     guard=method=='legacy_guard', common=not method.startswith('legacy'),
                     blind=method=='nine', max_augmented=0 if method=='none' else 2)
        monitor = Monitor(obs['anchors'], obs['heights'][0], obs['prior'], cfg)
        sequence = []
        for i, t in enumerate(ts):
            odo = obs['increments'][i-1] if i else np.zeros(4)
            sequence.append(monitor.step(t, obs['ranges'][i], odo, obs['heights'][i]))
    for i, out in enumerate(sequence):
        for robot, level in enumerate(out['hpl']):
            x, y = out['xy'][robot]
            yield dict(run=obs['id'], epoch=i, time_s=ts[i], robot=robot+1, method=method,
                       prior=prior, modes=modes, risk=risk, issued=level is not None, hpl_m=level,
                       x_m=x, y_m=y, status=out['status'],
                       alert_1m=None if level is None else level>1.,
                       alert_10cm=None if level is None else level>.1,
                       boundary_status=out.get('boundary_status',''),
                       missing_links=int((~np.isfinite(np.asarray(obs['ranges'][i],float))).sum()),
                       augmented='|'.join(out['augmented']), selected='|'.join(out['selected']))


def write_csv(path, rows):
    rows = iter(rows)
    first = next(rows)
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(first), lineterminator='\n')
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('observation', type=Path, help='observation JSON.gz from lunar/generate or equivalent')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--method', choices=METHODS, default='selective')
    parser.add_argument('--prior', choices=('feedback','odom'), default='feedback')
    parser.add_argument('--modes', type=int, choices=(9,11), default=11)
    parser.add_argument('--risk', type=float, choices=(.01,.00001), default=.01)
    args = parser.parse_args()
    write_csv(args.out, estimate(open_json(args.observation), args.method, args.prior, args.modes, args.risk))

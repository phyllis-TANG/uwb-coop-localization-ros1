"""Replay a complete published input manifest with the frozen A monitor."""
import argparse
import csv
import gzip
import hashlib
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from generate import LAYOUTS
from monitor import Config, Monitor, NAMES
from replay import OBS_FIELDS, open_json, run as archived_run

# Preserve the archived checks across the first three changes, then switch
# to A's common geometry gate and augmented-mode retesting for method contrasts.
SETTINGS = {
    'guard': dict(guard=True),
    'eq6': {},
    'window11': dict(feedback=True),
    'window9': dict(feedback=True, mode_count=9),
    'window9fixed': dict(feedback=True, mode_count=9),
}
for method, options in [('selective', {}), ('none', dict(max_augmented=0)), ('nine', dict(blind=True))]:
    for risk in (.01, .00001):
        name = method if risk == .01 else method+'_tight'
        SETTINGS[name] = dict(common=True, feedback=True, phmi=risk, **options)


class FixedBoundaryMonitor(Monitor):
    """Apply the baseline 11-mode gate only to departing frames."""
    def _advance_boundary(self, old, new):
        current = self.names
        self.names = NAMES
        try:
            super()._advance_boundary(old, new)
        finally:
            self.names = current


def estimate(obs, name):
    if set(obs) != OBS_FIELDS or obs['times_s'] != list(range(91)):
        raise ValueError('Expected exactly the archived observation contract and 1 Hz clock')
    layout = obs['id'].split('_')[0]
    if not np.array_equal(np.asarray(obs['anchors'])[:, :2], LAYOUTS[layout]):
        raise ValueError('Wrong anchor geometry')
    options = dict(range_sigma=obs['sigma_range'], initial_sigma=obs['sigma_prior'],
                   odom_sigma=obs['sigma_motion'], guard=False)
    options.update(SETTINGS[name])
    monitor_type = FixedBoundaryMonitor if name == 'window9fixed' else Monitor
    monitor = monitor_type(obs['anchors'], obs['heights'][0], obs['prior'], Config(**options))
    output = []
    for i, t in enumerate(obs['times_s']):
        inc = obs['increments'][i-1] if i else np.zeros(4)
        start = time.perf_counter()
        result = monitor.step(t, obs['ranges'][i], inc, obs['heights'][i])
        runtime = time.perf_counter() - start
        missing = sum(value is None for value in obs['ranges'][i])
        for r, radius in enumerate(result['hpl']):
            x, y = result['xy'][r]
            output.append(dict(run=obs['id'], setting=name, rover=r+1, epoch=i, x=x, y=y,
                               hpl=radius, status=result['status'], missing=missing, wall=runtime))
    return output


def historical(obs):
    rows = []
    for i, (result, missing, wall, _) in enumerate(archived_run(obs, 'nine_bias_innovation')):
        for r, radius in enumerate(result['hpl']):
            x, y = result['xy'][r]
            rows.append(dict(run=obs['id'], setting='historical_nine', rover=r+1, epoch=i,
                             x=x, y=y, hpl=radius, status=result['status'], missing=missing, wall=wall))
    return rows


def score(job):
    root, run, out, historical_only, settings = job
    path = Path('observations', run+'.json.gz')
    obs = open_json(root/path)
    if obs['id'] != run:
        raise ValueError(run)
    rows = historical(obs) if historical_only else [row for name in settings for row in estimate(obs, name)]
    ref = open_json(root/'reference'/path.name)
    if ref['id'] != run or ref['times_s'] != obs['times_s']:
        raise ValueError(run)
    for row in rows:
        xy = ref['xyz'][row['epoch']][row['rover']-1][:2]
        row['pe'] = np.hypot(row['x']-xy[0], row['y']-xy[1])
    dest = out/(run+'.csv.gz')
    with gzip.open(dest.with_suffix('.tmp'), 'wt', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    dest.with_suffix('.tmp').replace(dest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--jobs', type=int, default=1)
    parser.add_argument('--historical-only', action='store_true')
    parser.add_argument('--settings', nargs='+', choices=SETTINGS, default=list(SETTINGS))
    args = parser.parse_args()
    with (args.inputs/'manifest.csv').open() as stream:
        records = list(csv.DictReader(stream))
    runs = [rec['run'] for rec in records]
    assert len(set(runs)) == len(runs)
    for rec in records:
        for subdir, field in [('observations','observation_sha256'), ('reference','reference_sha256')]:
            p = args.inputs/subdir/(rec['run']+'.json.gz')
            if hashlib.sha256(p.read_bytes()).hexdigest() != rec[field]:
                raise ValueError('Digest mismatch for '+str(p))
    args.output.mkdir(parents=True, exist_ok=False)
    jobs = [(args.inputs, run, args.output, args.historical_only, args.settings) for run in runs]
    with ProcessPoolExecutor(args.jobs) as pool:
        list(pool.map(score, jobs))

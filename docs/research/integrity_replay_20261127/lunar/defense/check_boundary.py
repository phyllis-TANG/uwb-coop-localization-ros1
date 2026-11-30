"""Check bit-identical entering priors in the paired 9/11 fault-bank comparison."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from replay_study import Config, Monitor, FixedBoundaryMonitor, open_json


def check(path):
    obs = open_json(path)
    conf = dict(range_sigma=obs['sigma_range'], initial_sigma=obs['sigma_prior'],
                odom_sigma=obs['sigma_motion'], guard=False, feedback=True)
    initial = (obs['anchors'], obs['heights'][0], obs['prior'])
    nine = FixedBoundaryMonitor(*initial, Config(mode_count=9, **conf))
    eleven = Monitor(*initial, Config(mode_count=11, **conf))
    for i, t in enumerate(obs['times_s']):
        motion = obs['increments'][i-1] if i else np.zeros(4)
        for monitor in (nine, eleven):
            monitor.step(t, obs['ranges'][i], motion, obs['heights'][i])
        for field in ('prior_mean','prior_cov','prior_bias'):
            np.testing.assert_array_equal(nine.frames[0][field], eleven.frames[0][field])
        assert nine.boundary_status == eleven.boundary_status
    return len(obs['times_s'])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('inputs',type=Path)
    p.add_argument('--jobs',type=int,default=1)
    args = p.parse_args()
    with ProcessPoolExecutor(args.jobs) as pool:
        print('Matched window priors at', sum(pool.map(check, sorted((args.inputs/'observations').glob('*.json.gz')))), 'joint epochs')

"""Convert arrived equal-stamp ground packets into the common monitor interface."""
import gzip
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT / 'tools/midterm_dual_robot_contract_a/ground_hcpl'))
from example import antenna_offset

SCENES = ('nominal', 'wall', 'peer_step', 'peer_ramp')
CARS = ('car1', 'car2')


def prepare(name, events, models, epoch):
    anchors = models['car1']['anchors_xyz_m']
    ids = sorted(anchors)
    buckets = {t: {} for t in range(1, 64)}
    for event in events:
        t, rem = divmod(event['header_epoch_ns'] - epoch, 10**9)
        if rem or t not in buckets or event['kind'] not in ('uwb', 'odom'):
            continue
        key = event['vehicle_id'], event['kind']
        assert key not in buckets[t] and event['receive_epoch_ns'] >= event['header_epoch_ns']
        buckets[t][key] = event
    offsets, ranges, receipts = [], [], []
    heights = [models[c]['antenna_height_m'] for c in CARS]
    for t, frames in buckets.items():
        assert len(frames) == 4
        receipts.append((max(v['receive_epoch_ns'] for v in frames.values()) - epoch)/1e9)
        assert t <= receipts[-1] < t + 1
        offsets.append([antenna_offset(frames[c,'odom']['value']['pose'],
                                       buckets[1][c,'odom']['value']['pose'], models[c]) for c in CARS])
        ranges.append([frames[c,'uwb']['value'][k] for c in CARS for k in ids] +
                      [frames['car1','uwb']['value']['node_0']])
    obs = dict(id=name, times_s=list(buckets), ranges=ranges, increments=np.diff(offsets, axis=0).tolist(),
               prior=[models[c]['start_antenna_xyz_m'][:2] for c in CARS], anchors=[anchors[k] for k in ids],
               heights=[heights]*63, sigma_prior=.2, sigma_range=.04, sigma_motion=.03)
    return obs, receipts


def archived(name):
    path = ROOT / 'docs/research/ground_b_round2/runtime' / name
    cfg = json.loads((path/'geometry.json').read_text())
    with gzip.open(path/'events.jsonl.gz', 'rt') as file:
        return prepare(name, map(json.loads,file), cfg['models'], cfg['epoch_ns'])


def generated(seed, scene):
    sys.path.insert(0, str(ROOT/'tools/ground_continuous_b'))
    from run_b import generate, simulate
    cfg, events, _ = generate(seed, scene)
    return prepare(f'{seed}_{scene}', events, cfg['models'], simulate.EPOCH_NS)

"""Verify the independent noise/fault pairing and unchanged geometry before scoring."""
import csv
from pathlib import Path
import sys

import numpy as np
from replay_study import open_json

def check(initial, independent):
    for name in ('route_20hz.csv', 'link_geometry.csv'):
        assert (initial/name).read_bytes() == (independent/name).read_bytes()
    with (independent/'manifest.csv').open() as stream:
        manifest = {row['run']: int(row['seed']) for row in csv.DictReader(stream)}
    assert len(manifest) == 120 and len(set(manifest.values())) == 30
    ramp = np.zeros((91, 9))
    ramp[30:60, 8] = np.minimum(.30, .02*np.arange(1,31))
    for i in range(1,31):
        runs = [f'L{layout}_{case}_S{i}' for layout in (1,2) for case in ('N','F')]
        assert len({manifest[run] for run in runs}) == 1
        obs = [open_json(independent/'observations'/(run+'.json.gz')) for run in runs]
        for run, record in zip(runs,obs):
            ref = open_json(independent/'reference'/(run+'.json.gz'))
            base = open_json(initial/'reference'/(run.split('_S')[0]+'_S1.json.gz'))
            assert ref['xyz'] == base['xyz'] and manifest[run] == ref['seed']
            for field in ('prior','increments','heights','times_s','sigma_range','sigma_motion','sigma_prior'):
                assert record[field] == obs[0][field]
        for n,f in [(obs[0],obs[1]),(obs[2],obs[3])]:
            np.testing.assert_allclose(np.array(f['ranges'])-n['ranges'],ramp,atol=1e-14,rtol=0)
    print('Verified 120 paired inputs, both route and geometry files, and the 91-epoch intervention.')

if __name__ == '__main__':
    check(*map(Path,sys.argv[1:]))

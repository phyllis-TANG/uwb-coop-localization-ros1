"""Archive first visible 20 Hz ticks compactly to reproduce measured delivery timing."""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from evaluate import PLAN


def freeze(directory, destination):
    names, digests, arrivals = [], [], []
    for path in sorted(directory.glob('*.json.gz')):
        with gzip.open(path,'rt') as f:
            data=json.load(f)
        names.append(data['obs']['id'])
        digests.append(data['input_sha256'])
        rows=data['rows']
        assert len(rows)==378
        arrivals.append(np.ceil(np.asarray([r['ready'] for r in rows])*20))
    assert len(names)==50*len(PLAN['scenes'])
    np.savez_compressed(destination,names=names,digests=digests,ticks=np.array(arrivals,dtype=np.uint16))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    p.add_argument('destination',type=Path)
    args=p.parse_args()
    freeze(args.directory,args.destination)

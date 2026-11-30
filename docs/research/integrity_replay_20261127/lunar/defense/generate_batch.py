"""Build an independent batch or regenerate an explicitly supplied list of seeds."""
import argparse
from pathlib import Path
import sys
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from generate import build, SEEDS, TERRAIN_RELATIVE_PATH

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('repo', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--seeds', type=Path, help='JSON array of 30 distinct integers')
    args = p.parse_args()
    seeds = json.loads(args.seeds.read_text()) if args.seeds else list(range(2026112901, 2026112931))
    if (len(seeds) != 30 or any(type(s) is not int or s < 0 for s in seeds)
            or len(set(seeds)) != 30 or set(seeds).intersection(SEEDS)):
        p.error('Expected 30 distinct held-out nonnegative integer seeds')
    args.out.mkdir(exist_ok=False, parents=True)
    build(args.repo/TERRAIN_RELATIVE_PATH, args.out, seeds)

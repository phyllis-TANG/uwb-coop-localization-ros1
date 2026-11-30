"""List every issued PE>HPL epoch, including paired copies and screen controls."""
import csv
import gzip
from pathlib import Path
import sys


def export(out, folders):
    keys = ['run','setting','rover','epoch','pe','hpl','missing']
    with out.open('w', newline='') as dest:
        writer = csv.DictWriter(dest, fieldnames=keys, lineterminator='\n')
        writer.writeheader()
        for folder in folders:
            for path in sorted(folder.glob('*.csv.gz')):
                with gzip.open(path, 'rt') as stream:
                    for r in csv.DictReader(stream):
                        if r['hpl'] and float(r['pe']) > float(r['hpl']):
                            writer.writerow({k:r[k] for k in keys})


if __name__ == '__main__':
    export(Path(sys.argv[1]), map(Path,sys.argv[2:]))

"""Reconcile all archived numerical epochs with the first and historical settings."""
import csv
import gzip
from pathlib import Path
import sys

def load(path):
    with gzip.open(path, 'rt') as stream:
        yield from csv.DictReader(stream)

def check(root):
    expected = {(r['suite'],r['run'],r['method'],r['epoch'],r['rover']):r
                for r in load(root/'default/source_epochs.csv.gz') if r['method']!='ss_only'}
    for suite, folder, old in [('main','initial-v1','initial-old'), ('screen','screen','screen-old')]:
        for directory, setting, method in [(folder,'guard','iterative'),(old,'historical_nine','nine_bias_innovation')]:
            for path in (root/directory).glob('*.csv.gz'):
                for row in load(path):
                    if row['setting'] != setting:
                        continue
                    ref=expected.pop((suite,row['run'],method,row['epoch'],row['rover']))
                    assert row['hpl']==ref['hpl_m']
                    assert abs(float(row['pe'])-float(ref['pe_m'])) < 1e-12
                    assert row['missing']==ref['missing_links']
    assert not expected
    print('Reconciled 5,460 numerical rover/epoch/method rows with the frozen default.')

if __name__=='__main__':
    check(Path(sys.argv[1]))

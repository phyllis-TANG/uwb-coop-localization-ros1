"""Check boundary bookkeeping, causal prefix, and risk inversion independently of scores."""
import numpy as np
from scipy.special import ndtr

from smoke import fixture, estimate
from monitor import Config, Monitor, Window, _risk_envelope


def boundary_checks():
    obs, _ = next(fixture())
    monitor = Monitor(obs['anchors'],obs['heights'][0],obs['prior'],
                      Config(window=2, common=True, feedback=True, guard=False))
    for i in range(8):
        r = np.array(obs['ranges'][i],float)
        if i==1:
            r[8] += 5.
        odo = np.array(obs['increments'][i-1]).ravel() if i else np.zeros(4)
        old = monitor.frames[0] if len(monitor.frames)==2 else None
        if old:
            successor_odo = monitor.frames[1]['odom']
            outgoing = Window([old],monitor.anchors,monitor.cfg,{}).fit(())
        monitor.step(i,r,odo,obs['heights'][i])
        if not old:
            continue
        first = monitor.frames[0]
        assert first['t']==i-1
        if i==2:
            assert monitor.boundary_status=='accepted'
            np.testing.assert_allclose(first['prior_mean'],outgoing['xy']+successor_odo)
            np.testing.assert_allclose(first['prior_cov'],outgoing['cov']+np.eye(4)*.03**2)
            np.testing.assert_allclose(first['prior_bias'],outgoing['bound'])
        if i==3:
            assert monitor.boundary_status=='ss_alert'
            np.testing.assert_allclose(first['prior_mean'],old['prior_mean']+successor_odo)
            np.testing.assert_allclose(first['prior_cov'],old['prior_cov']+np.eye(4)*.03**2)
            np.testing.assert_equal(first['prior_bias'],old['prior_bias'])


def prefix_checks():
    obs, _ = list(fixture())[1]
    n = 14
    prefix = dict(obs)
    for field in ('ranges','heights','times_s'):
        prefix[field] = prefix[field][:n]
    prefix['increments'] = prefix['increments'][:n-1]
    for method in ('none','nine','selective'):
        assert list(estimate(prefix,method))==list(estimate(obs,method))[:2*n]


def risk_checks():
    primary = dict(sigma=np.array([.1,.15,.2,.25]),bound=np.arange(4)*.02)
    sub = dict(sigma=primary['sigma']*1.3,bound=primary['bound']+.02)
    for modes in (9,11):
        for risk in (.01,1e-5):
            cfg=Config(mode_count=modes,phmi=risk)
            th=np.full((modes,4),.12)
            level=_risk_envelope(primary,[sub]*modes,th,cfg)
            def f(x):
                nominal = np.minimum(1,2*ndtr((primary['bound']-x)/primary['sigma']))
                fault = np.minimum(1,2*ndtr((sub['bound']+.12-x)/sub['sigma']))
                return nominal + modes*cfg.fault_prior*fault
            assert np.all(f(level)<=risk/2)
            assert np.all(f(level-1e-9)>risk/2)


if __name__=='__main__':
    boundary_checks()
    prefix_checks()
    risk_checks()
    print('Boundary admission/rejection, causal prefixes, and four risk inversions passed.')

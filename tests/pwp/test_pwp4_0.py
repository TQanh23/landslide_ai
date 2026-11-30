"""pwp4_0: the conclusion rule and the lambda scaling of the residual nets (experiments/pwp/pwp4_0/run_pwp4_0.py)."""
import numpy as np
import pytest

pytest.importorskip("torch")
try:
    from experiments.pwp.pwp4_0 import run_pwp4_0 as P
except FileNotFoundError:  # the import chain reads results/pwp1_1, which is not in git
    pytest.skip("results/pwp1_1 not on this machine", allow_module_level=True)


def test_conclude_boundaries():
    assert P.conclude(-2.0, [-1, -1, -1, -1, 5]) == "SIM_AI_BETTER_DIRECTION"
    assert P.conclude(-1.99, [-1] * 5) == "SIM_AI_NOT_BETTER"
    assert P.conclude(-5.0, [-1, -1, -1, 0.0, 5]) == "SIM_AI_NOT_BETTER"  # 3 of 5
    with pytest.raises(SystemExit):
        P.conclude(-5.0, [-1] * 4)


def test_scaled_multiplies_the_prediction_and_keeps_the_original():
    import torch
    bank = P.A.Bank(2)
    bank.add(np.linspace(0.2, 0.3, 300), np.zeros(300), 1, (20.0, 1.0), rain=np.zeros(300))
    bank.to_device("cpu")
    torch.manual_seed(0)
    net = P.A.make_net(8)
    net.sd.fill_(1.0)
    net.ymu.fill_(3.0)
    net.ysd.fill_(2.0)
    t = np.array([5, 200])
    p1, ph = (P.A.predict(n, bank, 0, t) for n in ([net], P.scaled([net], 0.25)))
    assert np.allclose(ph, 0.25 * p1)
    assert float(net.ysd) == 2.0

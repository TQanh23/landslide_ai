"""m14_9 gate G4: s_j and flip on toy models (one deciding feature: s ~ 1, flip = 1); labels and the sentence
template cover the 21 features."""
import importlib.util
import os

import numpy as np
import pandas as pd
import pytest

shap = pytest.importorskip("shap")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(scope="module")
def X9():
    cwd = os.getcwd()
    os.chdir(ROOT)  # the m14 scripts use repo-root relative paths
    try:
        spec = importlib.util.spec_from_file_location("run_m14_9_xai",
                                                      os.path.join(ROOT, "experiments/temporal/m14/run_m14_9_xai.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        os.chdir(cwd)
    return mod


def toy(kind):
    from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
    rng = np.random.default_rng(0)
    X = pd.DataFrame(rng.normal(size=(4000, 3)), columns=["a", "rain_1h", "c"])
    y = (X["rain_1h"] > 0.5).astype(int)  # only rain_1h decides
    m = (HistGradientBoostingClassifier(max_iter=50, random_state=0) if kind == "HGB" else
         RandomForestClassifier(n_estimators=30, min_samples_leaf=20, random_state=0))
    m.fit(X, y)
    Xb = X.iloc[:50].assign(rain_1h=2.0).reset_index(drop=True)
    Xbm = Xb.assign(rain_1h=-2.0)
    return m, Xb, Xbm


@pytest.mark.parametrize("kind", ["HGB", "RF"])
def test_one_deciding_feature(X9, kind):
    m, Xb, Xbm = toy(kind)
    e = shap.TreeExplainer(m)
    (pb, eb), (pm, em) = X9.tree_shap(e, Xb), X9.tree_shap(e, Xbm)
    f = (lambda X: m.decision_function(X)) if kind == "HGB" else (lambda X: m.predict_proba(X)[:, 1])
    assert np.abs(pb.sum(1) + eb - f(Xb)).max() < 1e-6 and eb == em
    d, s = X9.shares(pb, pm, f(Xb), f(Xbm))
    assert (d > 0).all()
    assert np.allclose(s.sum(1), 1.0)
    assert abs(np.median(s[:, 1]) - 1.0) < 0.05 and (s[:, 1] > 0.8).all(), s[:, 1]  # noise splits on a, c remain
    p = lambda X: m.predict_proba(X)[:, 1]  # noqa: E731
    tau = 0.5
    assert (p(Xb) >= tau).all() and (p(Xbm) < tau).all()
    flipped = X9.flip_rows(Xb, Xbm)
    assert float((p(flipped) < tau).mean()) == 1.0
    assert (Xb["rain_1h"] == 2.0).all()  # flip_rows copies


def test_shares_drop_nonpositive_delta(X9):
    d, s = X9.shares(np.ones((2, 3)), np.zeros((2, 3)), np.array([1.0, 0.0]), np.array([0.0, 0.5]))
    assert d.tolist() == [1.0, -0.5] and np.isnan(s[1]).all() and s[0].tolist() == [1.0, 1.0, 1.0]


def test_verdict_rules(X9):
    assert X9.q9a({"A1": 0.6, "RF6": 0.5}, {"A1": 0.7, "RF6": 0.5}) == "SHORTCUT_VISIBLE"
    assert X9.q9a({"A1": 0.1, "RF6": 0.2}, {"A1": 0.3, "RF6": 0.4}) == "NOT_VISIBLE"
    assert X9.q9a({"A1": 0.6, "RF6": 0.2}, {"A1": 0.3, "RF6": 0.4}) == "PARTIAL"
    assert X9.q9b({"A1_0": 0.6, "RF6_0": 0.8, "R7_all": 0.3, "H7_all": 0.1}) == ("CONTRAST_CONFIRMED", 0.6)
    assert X9.q9b({"A1_0": 0.6, "RF6_0": 0.8, "R7_all": 0.31, "H7_all": 0.1})[0] == "NO_CONTRAST"


def test_labels_and_sentence_cover_21_features(X9):
    F = X9.FEATURES
    assert len(F) == 21
    labels = [X9.label(f) for f in F]
    assert len(set(labels)) == 21 and all("{" not in x for x in labels)
    assert X9.label("x_60") == "độ ẩm 60 cm (%)" and X9.label("rain_24h") == "mưa 24 h (mm)"
    assert X9.label("valid24_20") == "tỷ lệ dữ liệu hợp lệ 24 h ở 20 cm"
    when = pd.Timestamp("2024-09-09 15:30")
    for i in range(0, 21, 3):
        top = [(F[j], 1.234, 0.0123) for j in range(i, i + 3)]
        s = X9.sentence(when, "k2 · RUN", top, True)
        assert s.startswith("R7 (chạy song song) bật lúc 15:30 09/09 tại nút k2 · RUN. Ba yếu tố đẩy điểm lên nhiều nhất: ")
        assert all(X9.label(f) in s for f, _, _ in top) and "(+1,23 điểm %)" in s
        assert s.endswith("WSR lúc này: BẬT. Đây là giải thích của mô hình, không phải nguyên nhân vật lý.")
    assert X9.value_text("x_20", np.nan) == "không có" and X9.value_text("d7_40", 0.5) == "+0,50"
    phi = np.zeros(21)
    phi[[3, 18]] = [0.02, 0.05]
    assert [f for f, _, _ in X9.top3(phi, np.arange(21.0))] == ["rain_1h", "d7_20"]

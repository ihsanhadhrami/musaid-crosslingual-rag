from musaid.evaluation.calibrate import kappa
from musaid.evaluation.compare import randomization_p


def test_randomization_p():
    assert randomization_p([1, 0, 1], [1, 0, 1]) == 1.0
    assert randomization_p([1.0] * 12, [0.0] * 12) < 0.002  # 2 / 2**12
    assert abs(randomization_p([1, 1], [0, 0]) - 0.5) < 0.02


def test_kappa():
    assert kappa([True, False], [True, False]) == 1.0
    assert kappa([True, True], [True, True]) is None  # nothing to disagree about
    assert kappa([True, True, False, False], [True, False, True, False]) == 0.0

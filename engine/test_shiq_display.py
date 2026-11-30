"""shIQ display evidence ceiling: never more than one level above the highest level played."""
from engine import shiq_display as D


def test_ceiling_eases_toward_one_level_up_and_inverts():
    assert D._ceil(3.4, 3.5) == 3.4                      # at or below level played: unchanged
    for d in (3.6, 4.0, 4.44, 6.0):
        c = D._ceil(d, 3.5)
        assert 3.5 < c < 4.0                              # never reaches 4.0
        assert abs(D._unceil(c, 3.5) - d) < 1e-6
    assert D._ceil(4.0, 3.5) < D._ceil(4.44, 3.5)          # order kept
    assert D._ceil(4.44, None) == 4.44                     # no evidence info: unchanged

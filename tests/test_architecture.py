import pytest

from tools.architecture import read, validate


def test_backlog_order_and_references():
    plan, asr, adr = map(read, ("backlog", "ASR", "ADR"))
    validate(plan, asr, adr)
    for wrong in ("P11 | 1.1.0 | P11", "G01 | 1.1.0 | G01", "P11 | 0.9.0 | G01"):
        with pytest.raises(ValueError):
            validate(plan.replace("P11 | 1.1.0 | G01", wrong), asr, adr)
    with pytest.raises(ValueError):
        validate(plan, "", adr)
    with pytest.raises(ValueError):
        validate(plan, asr, "")

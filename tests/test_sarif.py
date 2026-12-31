import json

import pytest
from tools.check_sarif import verify


def test_gate_requires_complete_clean_results(tmp_path):
    with pytest.raises(ValueError):
        verify(tmp_path)
    path = tmp_path / "code.sarif"
    run = dict(tool=dict(driver=dict(name="CodeQL")), results=[])
    path.write_text(json.dumps(dict(runs=[run])))
    verify(tmp_path)
    other = tmp_path / "other.sarif"
    for runs in (
        [],
        [dict(run, results=None)],
        [dict(run, invocations=[dict(executionSuccessful=False)])],
        [run, dict(run, results=[dict(level="note", baselineState="unchanged")])],
    ):
        other.write_text(json.dumps(dict(runs=runs)))
        with pytest.raises(ValueError):
            verify(tmp_path)

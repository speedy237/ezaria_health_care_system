"""Options de generation Synthea ciblee (lot 04)."""

from pathlib import Path

import pytest

from ezaria_acq.connectors.synthea import FetchError, build_command, keep_module


def test_keep_module_targets_condition() -> None:
    m = keep_module("254837009")
    cond = m["states"]["Initial"]["conditional_transition"][0]["condition"]
    assert cond["codes"][0]["code"] == "254837009" and m["states"]["Keep"]["type"] == "Terminal"


def test_build_command_optional_filters(tmp_path: Path) -> None:
    p = {"seed": "7", "reference_date": "20261201", "state": "Massachusetts", "gender": "F",
         "age": "50-80", "keep_condition": "254837009"}
    cmd = build_command(Path("s.jar"), p, 3, tmp_path / "run")
    assert cmd[cmd.index("-g") + 1] == "F" and cmd[cmd.index("-a") + 1] == "50-80"
    assert cmd[cmd.index("-k") + 1].endswith("keep_254837009.json")
    assert cmd[-1] == "Massachusetts"


@pytest.mark.parametrize("bad", [{"gender": "X"}, {"age": "50"}, {"keep_condition": "abc"}])
def test_build_command_rejects_bad_options(tmp_path: Path, bad: dict) -> None:
    p = {"seed": "7", "reference_date": "20261201", "state": "Massachusetts", **bad}
    with pytest.raises(FetchError):
        if "keep_condition" in bad:
            keep_module(bad["keep_condition"])
        build_command(Path("s.jar"), p, 3, tmp_path / "run")

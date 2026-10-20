import pytest

from run_app import parse_args, window_options


def test_launcher_options_never_open_gui_for_smoke_mode():
    args = parse_args(["--no-open", "--port", "0", "--sandbox-root", "/tmp/macbutler-test"])
    assert args.no_open is True
    assert args.port == 0
    assert args.sandbox_root.name == "macbutler-test"
    assert window_options()["min_size"] == (780, 600)


@pytest.mark.parametrize("value", ["-1", "65536", "word"])
def test_invalid_port_rejected_before_start(value):
    with pytest.raises(SystemExit):
        parse_args(["--port", value])

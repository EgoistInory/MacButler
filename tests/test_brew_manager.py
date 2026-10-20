import json
import subprocess

import pytest

from backend.core.brew_manager import BrewManager


def test_brew_unavailable_is_graceful(roots):
    manager = BrewManager(roots)
    assert manager.installed().casks == []
    assert manager.search("reader").casks == []
    assert manager.installed().message
    assert manager.action("install", "reader").ok is False


def test_brew_installed_outdated_and_search(roots):
    def run(args, **kwargs):
        assert kwargs.get("shell", False) is False
        if "outdated" in args:
            output = {"casks": [{"name": "reader", "current_version": "2.0"}]}
        elif "search" in args:
            return subprocess.CompletedProcess(args, 0, "reader\nreader-pro\n", "")
        else:
            output = {"casks": [{"token": "reader", "name": ["Reader"], "version": "2.0", "installed": "1.0", "desc": "Read files"}]}
        return subprocess.CompletedProcess(args, 0, json.dumps(output), "")
    manager = BrewManager(roots, brew_path="/fake/brew", command_runner=run)
    installed = manager.installed().casks[0]
    assert installed.token == "reader"
    assert installed.installed_version == "1.0"
    assert installed.outdated is True
    assert [c.token for c in manager.search("reader").casks] == ["reader", "reader-pro"]


@pytest.mark.parametrize("token", ["--force", "a;touch /tmp/x", "../foo", "a b", "", "a\nfoo"])
def test_brew_token_injection_is_rejected(roots, token):
    with pytest.raises(ValueError):
        BrewManager(roots).action("install", token)


def test_brew_action_and_timeout(roots):
    def run(args, **kwargs):
        assert args == ["/fake/brew", "install", "--cask", "reader"]
        assert kwargs["env"]["NONINTERACTIVE"] == "1"
        return subprocess.CompletedProcess(args, 0, "installed reader", "")
    assert BrewManager(roots, brew_path="/fake/brew", command_runner=run).action("install", "reader").ok
    def timeout(args, **kwargs):
        raise subprocess.TimeoutExpired(args, 1)
    manager = BrewManager(roots, brew_path="/fake/brew", command_runner=timeout)
    assert manager.action("install", "reader").ok is False
    assert manager.installed().message


def test_brew_malformed_response_and_failure(roots):
    def run(args, **kwargs):
        return subprocess.CompletedProcess(args, 0, "not json", "")
    assert BrewManager(roots, brew_path="/fake/brew", command_runner=run).installed().message

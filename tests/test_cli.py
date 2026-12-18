import importlib

import pytest

from eidothea import cli


@pytest.mark.parametrize("name", cli.COMMANDS)
def test_every_command_resolves_to_a_main(name):
    target, _, func = cli.COMMANDS[name][0].partition(":")
    module = importlib.import_module(f"eidothea.{target}")
    assert callable(getattr(module, func or "main"))


def test_help_lists_every_command(capsys):
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert all(name in out for name in cli.COMMANDS)


def test_unknown_command_exits_2(capsys):
    assert cli.main(["nope"]) == 2

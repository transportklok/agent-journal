from journal.features.plugins.commands.plugin_command import PluginCommand
from journal.support.caller import Caller
from journal.support.caller_variables import CallerVariables


def test_a_relative_folder_resolves_against_the_callers_folder(tmp_path):
    (tmp_path / "scripts" / "comeback").mkdir(parents=True)
    caller = Caller("main", folder=str(tmp_path))
    assert PluginCommand.source("scripts/comeback", caller) == str((tmp_path / "scripts" / "comeback").resolve())


def test_a_git_address_an_absolute_path_and_a_missing_folder_stay_as_given(tmp_path):
    caller = Caller("main", folder=str(tmp_path))
    for source in ("https://example.com/plugin.git", "/elsewhere/plugin", "nothing/here"):
        assert PluginCommand.source(source, caller) == source


def test_a_caller_without_a_folder_keeps_the_source(tmp_path):
    (tmp_path / "plugin").mkdir()
    assert PluginCommand.source("plugin", Caller("main")) == "plugin"


def test_the_shells_working_folder_reaches_the_caller(tmp_path):
    variables = CallerVariables.read({"PWD": str(tmp_path)}, "claude", (), ())
    assert variables.caller().folder == str(tmp_path)
    assert CallerVariables.parsed(variables.body(), "claude").caller().folder == str(tmp_path)

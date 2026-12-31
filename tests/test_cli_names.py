"""Every command has a name of its own: a second one with the same name would silently take the place of the first."""

from collections import Counter

from opendiscourse_research.cli import app


def test_no_two_commands_share_a_name() -> None:
    names = [command.name or command.callback.__name__.replace("_", "-") for command in app.registered_commands if command.callback]
    names += [group.name for group in app.registered_groups if group.name]
    assert [name for name, times in Counter(names).items() if times > 1] == []

from cogs.help import visible_sections


def test_help_sections_hide_privileged_commands():
    public = visible_sections(staff=False, owner=False)
    assert [name for name, _ in public] == ["Everyone"]
    public_commands = {command for command, _ in public[0][1]}
    assert {"/help", "/ticket-info", "/ticket-close"}.issubset(public_commands)
    assert not any("/add-owner" in command for _, commands in public for command, _ in commands)

    staff = visible_sections(staff=True, owner=False)
    assert [name for name, _ in staff] == ["Everyone", "Staff"]
    assert not any(command.startswith("/add-owner") for _, commands in staff for command, _ in commands)

    owner = visible_sections(staff=True, owner=True)
    assert [name for name, _ in owner] == ["Everyone", "Staff", "Owners"]
    assert any(command.startswith("/add-owner") for _, commands in owner for command, _ in commands)


def test_help_lists_every_registered_command_with_parameters_described():
    listed = {command for _, commands in visible_sections(staff=True, owner=True) for command, _ in commands}
    assert listed == {
        "/help", "/ticket-info", "/ticket-close", "/ticketpanel", "/ticket-setup",
        "/ticket-queue", "/ticket-claim", "/ticket-transfer", "/ticket-reopen",
        "/ticket-logs", "/mark", "/stats", "/staff-leaderboard",
        "/set-staff-category", "/staff-available", "/add-staff", "/remove-staff",
        "/add-owner", "/remove-owner", "/reset-claims",
    }

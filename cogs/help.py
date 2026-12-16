"""Permission-aware, ephemeral command guide for the Holy Boosts bot."""
import discord
from discord import app_commands
from discord.ext import commands

from utils.embeds import PURPLE
from utils.permissions import is_owner, is_staff_user

# Keep these descriptions aligned with the registered commands and their handlers.
EVERYONE_COMMANDS = (
    ("/help", "Show this private guide to commands available to you."),
    ("/ticket-info", "Show this ticket's details (ticket opener or staff/owner only)."),
    ("/ticket-close", "Request closure of your ticket (ticket opener or staff/owner only)."),
)
STAFF_COMMANDS = (
    ("/ticketpanel", "Publish the support ticket panel in the current channel."),
    ("/ticket-setup", "Check configured staff roles and ticket setup guidance."),
    ("/ticket-queue", "List up to 25 unclaimed, open tickets."),
    ("/ticket-claim", "Claim the ticket in this channel and move it to your configured category; requires you to be available."),
    ("/ticket-transfer", "Transfer this ticket to another configured staff member with a valid destination category."),
    ("/ticket-reopen", "Reopen a ticket by number, restoring its channel if it was deleted."),
    ("/ticket-logs", "Show the 15 most recent ticket audit events."),
    ("/mark", "Mark an invoice as replaced globally so it cannot be reused."),
    ("/stats", "Show your ticket statistics; owners may optionally inspect another staff member."),
    ("/staff-leaderboard", "View the paginated staff claims/resolutions leaderboard."),
    ("/set-staff-category", "Set your own destination category for tickets you claim."),
    ("/staff-available", "Toggle your own availability to claim tickets."),
)
OWNER_COMMANDS = (
    ("/add-staff", "Add a runtime staff role (select a role)."),
    ("/remove-staff", "Remove a runtime staff role (select a role)."),
    ("/add-owner", "Add a bot owner (select a user)."),
    ("/remove-owner", "Remove a bot owner (select a user)."),
    ("/reset-claims", "Reset another staff member's lifetime claim count; historical claims and assignments are preserved."),
)


def visible_sections(*, staff: bool, owner: bool):
    """Return only the help sections appropriate for the invoking user."""
    sections = [("Everyone", EVERYONE_COMMANDS)]
    if staff or owner:
        sections.append(("Staff", STAFF_COMMANDS))
    if owner:
        sections.append(("Owners", OWNER_COMMANDS))
    return sections


class Help(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="help", description="Show available Holy Boosts commands")
    async def help(self, interaction: discord.Interaction):
        owner = await is_owner(self.bot, interaction.user.id)
        staff = owner or await is_staff_user(self.bot, interaction.user)
        embed = discord.Embed(
            title=f"{self.bot.emoji_manager['question']} Holy Boosts Help",
            description="Available slash commands are grouped by access level. Responses are private to you.",
            color=PURPLE,
        )
        for title, commands_list in visible_sections(staff=staff, owner=owner):
            embed.add_field(
                name=f"{self.bot.emoji_manager['sparkles']} {title}",
                value="\n".join(f"**{name}** — {description}" for name, description in commands_list),
                inline=False,
            )
        embed.set_footer(text="Some ticket commands can only be used in the relevant ticket channel.")
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot):
    await bot.add_cog(Help(bot))

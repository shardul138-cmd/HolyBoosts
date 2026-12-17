import discord
from discord import app_commands
from discord.ext import commands
from utils.permissions import is_staff_user, is_owner
from cogs.tickets import log_event

class ResetSelect(discord.ui.Select):
    def __init__(self, members):
        super().__init__(placeholder='Select staff member to reset', min_values=1, max_values=1,
            options=[discord.SelectOption(label=(m.display_name[:100]), value=str(m.id)) for m in members[:25]])
    async def callback(self, interaction):
        if interaction.user.id != self.view.owner_id: return await interaction.response.send_message('Only the requesting owner can select.', ephemeral=True)
        self.view.target_id=int(self.values[0]); member=interaction.guild.get_member(self.view.target_id)
        await interaction.response.edit_message(content=f'Reset lifetime claims for {member.mention if member else self.view.target_id}? Historical claim rows and assignments will be preserved.', view=ResetConfirm(self.view.owner_id,self.view.target_id))

class ResetPicker(discord.ui.View):
    def __init__(self, owner, members):
        super().__init__(timeout=90); self.owner_id=owner
        self.add_item(ResetSelect(members))
        self.add_item(ResetCancel())

class ResetCancel(discord.ui.Button):
    def __init__(self): super().__init__(label='Cancel', style=discord.ButtonStyle.secondary)
    async def callback(self,i):
        if i.user.id!=self.view.owner_id:return await i.response.send_message('Only the requesting owner can cancel.',ephemeral=True)
        await i.response.edit_message(content='Cancelled.',view=None)

class ResetConfirm(discord.ui.View):
    def __init__(self, owner, target): super().__init__(timeout=60); self.owner_id=owner; self.target_id=target
    @discord.ui.button(label='Confirm reset',style=discord.ButtonStyle.danger)
    async def confirm(self,i,b):
        if i.user.id!=self.owner_id:return await i.response.send_message('Only the requesting owner can confirm.',ephemeral=True)
        await i.client.db.reset_claims(self.target_id); await log_event(i.client,'claims_reset',actor=self.owner_id,detail=f'target {self.target_id}')
        await i.response.edit_message(content='Claim count reset. Claim history and assigned tickets were preserved.',view=None)
    @discord.ui.button(label='Cancel',style=discord.ButtonStyle.secondary)
    async def cancel(self,i,b):
        if i.user.id!=self.owner_id:return await i.response.send_message('Only the requesting owner can cancel.',ephemeral=True)
        await i.response.edit_message(content='Cancelled.',view=None)

class Staff(commands.Cog):
    def __init__(self,bot): self.bot=bot
    @app_commands.command(name='stats',description='Show staff ticket statistics')
    async def stats(self,i,staff:discord.Member=None):
        if not await is_staff_user(self.bot,i.user): return await i.response.send_message('Staff only.',ephemeral=True)
        target=staff if staff and await is_owner(self.bot,i.user.id) else i.user
        ts=await self.bot.db.list_tickets('WHERE claimed_by=?',(target.id,)); ratings=await self.bot.db.average(target.id)
        claimed=await self.bot.db.claim_count(target.id)
        assigned=sum(t['status'] not in ('Closed','Archived','Resolved') for t in ts)
        resolved=sum(t['status']=='Resolved' for t in ts); closed=sum(t['status']=='Closed' for t in ts)
        recent=', '.join(f"HOLY-{t['ticket_no']:04d}" for t in ts[:5]) or 'None'
        avg=f"{ratings['avg']:.2f} ({ratings['count']} ratings)" if ratings and ratings['avg'] is not None else 'No ratings'
        await i.response.send_message(f'**{target.display_name}**\nTotal claimed: {claimed}\nCurrently assigned: {assigned}\nResolved: {resolved}\nClosed: {closed}\nRecent tickets: {recent}\nAverage rating: {avg}',ephemeral=True)
    @app_commands.command(name='reset-claims',description='Reset staff lifetime claims (owner only)')
    async def reset(self,i):
        if not await is_owner(self.bot,i.user.id): return await i.response.send_message('Owner only.',ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        members=[m for m in i.guild.members if not m.bot and await is_staff_user(self.bot,m)]
        members=[m for m in members if m.id!=i.user.id]
        if not members:return await i.followup.send('No eligible staff found (an owner cannot reset their own claims).',ephemeral=True)
        await i.followup.send('Select a staff member. You cannot reset your own claims.',view=ResetPicker(i.user.id,members),ephemeral=True)
async def setup(bot): await bot.add_cog(Staff(bot))

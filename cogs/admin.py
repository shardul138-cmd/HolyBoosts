import discord
from discord import app_commands
from discord.ext import commands
from utils.permissions import is_staff_user,is_owner
from cogs.tickets import log_event

class Admin(commands.Cog):
    def __init__(self,bot):self.bot=bot
    @app_commands.command(name='mark',description='Mark an invoice as replaced globally')
    async def mark(self,i,invoice_id:str):
        if not await is_staff_user(self.bot,i.user):return await i.response.send_message('Staff/owner only.',ephemeral=True)
        t=await self.bot.db.by_channel(i.channel.id);n=t['ticket_no'] if t else None
        if not await self.bot.db.mark_replaced(invoice_id,i.user.id,n):return await i.response.send_message('This invoice has already been marked as replaced.',ephemeral=True)
        await log_event(self.bot,'marked_replaced',n,i.user.id,invoice_id)
        await i.response.send_message('Invoice marked replaced globally.',ephemeral=True)
    @app_commands.command(name='ticket-logs',description='Show recent ticket audit events')
    async def logs(self,i):
        if not await is_staff_user(self.bot,i.user):return await i.response.send_message('Staff only.',ephemeral=True)
        rows=await self.bot.db.all('SELECT * FROM logs ORDER BY id DESC LIMIT 15')
        await i.response.send_message('\n'.join(f"{r['event']} · ticket {r['ticket_no']} · actor {r['actor']} · {r['created_at']}" for r in rows) or 'No events.',ephemeral=True)
    @app_commands.command(name='add-owner',description='Add bot owner')
    async def addowner(self,i,user:discord.User):
        if not await is_owner(self.bot,i.user.id):return await i.response.send_message('Owner only.',ephemeral=True)
        await self.bot.db.owner(user.id);await self.bot.db.log('owner_added',actor=i.user.id,detail=user.id)
        await i.response.send_message('Owner added.',ephemeral=True)
    @app_commands.command(name='remove-owner',description='Remove bot owner')
    async def delowner(self,i,user:discord.User):
        if not await is_owner(self.bot,i.user.id):return await i.response.send_message('Owner only.',ephemeral=True)
        await self.bot.db.owner(user.id,False);await self.bot.db.log('owner_removed',actor=i.user.id,detail=user.id)
        await i.response.send_message('Owner removed.',ephemeral=True)
    @app_commands.command(name='add-staff',description='Add a runtime staff role')
    async def addstaff(self,i,role:discord.Role):
        if not await is_owner(self.bot,i.user.id):return await i.response.send_message('Owner only.',ephemeral=True)
        await self.bot.db.add_staff_role(role.id);await self.bot.db.log('staff_role_added',actor=i.user.id,detail=role.id)
        await i.response.send_message('Staff role added immediately to runtime authorization and ticket permissions.',ephemeral=True)
    @app_commands.command(name='remove-staff',description='Remove a runtime staff role')
    async def removestaff(self,i,role:discord.Role):
        if not await is_owner(self.bot,i.user.id):return await i.response.send_message('Owner only.',ephemeral=True)
        await self.bot.db.remove_staff_role(role.id);await self.bot.db.log('staff_role_removed',actor=i.user.id,detail=role.id)
        await i.response.send_message('Runtime staff role removed. Environment-configured roles remain configured.',ephemeral=True)
    @app_commands.command(name='set-staff-category',description='Set ticket claim destination category')
    async def setcat(self,i,category:discord.CategoryChannel):
        if not await is_staff_user(self.bot,i.user):return await i.response.send_message('Staff only.',ephemeral=True)
        await self.bot.db.set_category(i.user.id,category.id);await i.response.send_message(f'Claimed tickets will move to {category.name}.',ephemeral=True)
    @app_commands.command(name='staff-available',description='Toggle your availability')
    async def availability(self,i):
        if not await is_staff_user(self.bot,i.user):return await i.response.send_message('Staff only.',ephemeral=True)
        v=await self.bot.db.toggle_available(i.user.id);await self.bot.db.log('availability',actor=i.user.id,detail='available' if v else 'unavailable')
        await i.response.send_message('You are now available.' if v else 'You are now unavailable.',ephemeral=True)
async def setup(bot):await bot.add_cog(Admin(bot))

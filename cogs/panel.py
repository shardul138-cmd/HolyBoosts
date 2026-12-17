import discord
from discord import app_commands
from discord.ext import commands
from utils.embeds import panel_embed
from cogs.tickets import PanelView
from utils.permissions import is_staff_user
class Panel(commands.Cog):
 def __init__(self,b):self.bot=b
 @app_commands.command(name='ticketpanel',description='Publish HOLY BOOSTS ticket panel')
 async def panel(self,i):
  if not await is_staff_user(self.bot,i.user):return await i.response.send_message('Staff only.',ephemeral=True)
  await i.response.defer(ephemeral=True,thinking=True)
  e=panel_embed()
  try:
   f=discord.File('assets/banner.png',filename='banner.png');e.set_image(url='attachment://banner.png');await i.channel.send(embed=e,view=PanelView(),file=f)
  except FileNotFoundError:await i.channel.send(embed=e,view=PanelView())
  await i.followup.send('Support panel published.',ephemeral=True)
async def setup(bot):await bot.add_cog(Panel(bot))

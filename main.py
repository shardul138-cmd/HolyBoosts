import asyncio,logging,discord
from discord.ext import commands
from config import Config
from database import Database
from utils.emojis import EmojiManager
logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(name)s: %(message)s')
class HolyBot(commands.Bot):
 def __init__(self):
  i=discord.Intents.default();i.guilds=True;i.members=True;i.message_content=True
  super().__init__(command_prefix='!',intents=i);self.db=Database(Config.database_path);self.emoji_manager=EmojiManager();self.http_session=None
 async def setup_hook(self):
  import aiohttp
  await self.db.open();self.http_session=aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12))
  for ext in ('cogs.tickets','cogs.panel','cogs.staff','cogs.admin','cogs.replacement','cogs.leaderboard','cogs.help'):await self.load_extension(ext)
  from cogs.tickets import register_persistent_views
  register_persistent_views(self)
  if Config.guild_id:
   g=discord.Object(id=Config.guild_id);self.tree.copy_global_to(guild=g);await self.tree.sync(guild=g)
  else:await self.tree.sync()
 async def on_ready(self):
  await self.emoji_manager.load(self.get_guild(Config.guild_id) if Config.guild_id else None);logging.info('Ready as %s',self.user)
 async def close(self):
  if self.http_session:await self.http_session.close()
  await self.db.close();await super().close()
 async def on_message(self,m):
  if m.guild and not m.author.bot:
   t=await self.db.by_channel(m.channel.id)
   if t:await self.db.log('message',t['ticket_no'],m.author.id)
  await self.process_commands(m)
bot=HolyBot()
@bot.tree.error
async def app_error(i,e):
 logging.getLogger('holyboosts').error('Command failed: %s',type(e).__name__)
 try:
  if i.response.is_done():await i.followup.send('Something went wrong. The team has been notified.',ephemeral=True)
  else:await i.response.send_message('Something went wrong. The team has been notified.',ephemeral=True)
 except discord.HTTPException:pass
async def run():
 if not Config.token:raise RuntimeError('DISCORD_TOKEN is required')
 async with bot:await bot.start(Config.token)
if __name__=='__main__':asyncio.run(run())

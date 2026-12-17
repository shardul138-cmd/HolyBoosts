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
  logging.info('Opening SQLite database at %s',self.db.path)
  await self.db.open();self.http_session=aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12))
  for ext in ('cogs.tickets','cogs.panel','cogs.staff','cogs.admin','cogs.replacement','cogs.leaderboard','cogs.help'):await self.load_extension(ext)
  from cogs.tickets import register_persistent_views
  register_persistent_views(self)
  if Config.guild_id:
   g=discord.Object(id=Config.guild_id);self.tree.copy_global_to(guild=g);synced=await self.tree.sync(guild=g)
   logging.info('Synced %d application commands to guild %s: %s',len(synced),Config.guild_id,', '.join(c.name for c in synced))
  else:
   synced=await self.tree.sync()
   logging.info('Synced %d global application commands: %s',len(synced),', '.join(c.name for c in synced))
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
async def respond_to_app_error(interaction, error):
 logger=logging.getLogger('holyboosts')
 logger.error('Application command failed', exc_info=(type(error),error,error.__traceback__))
 message='Something went wrong while running this command. The team has been notified.'
 try:
  if interaction.response.is_done():
   await interaction.followup.send(message,ephemeral=True)
  else:
   await interaction.response.send_message(message,ephemeral=True)
 except Exception:
  # An expired/invalid interaction token can prevent delivery, but must not hide the original failure.
  logger.exception('Could not send application-command error response')

@bot.tree.error
async def app_error(interaction,error):
 await respond_to_app_error(interaction,error)
async def run():
 if not Config.token:raise RuntimeError('DISCORD_TOKEN is required')
 async with bot:await bot.start(Config.token)
if __name__=='__main__':asyncio.run(run())

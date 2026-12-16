from discord.ext import commands
class Replacement(commands.Cog):
 def __init__(self,b):self.bot=b
async def setup(bot):await bot.add_cog(Replacement(bot))

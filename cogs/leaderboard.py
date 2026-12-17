import discord
from discord import app_commands
from discord.ext import commands
from utils.permissions import is_staff_user

class BoardView(discord.ui.View):
    def __init__(self,bot,guild_id,rows,page=0):
        super().__init__(timeout=180);self.bot=bot;self.guild_id=guild_id;self.rows=rows;self.page=page;self.per_page=10;self.refresh()
    def refresh(self):
        self.clear_items()
        self.add_item(BoardButton('Previous',-1,disabled=self.page<=0))
        self.add_item(BoardButton('Next',1,disabled=(self.page+1)*self.per_page>=len(self.rows)))
    async def render(self):
        guild=self.bot.get_guild(self.guild_id); lines=[]
        for row in self.rows[self.page*self.per_page:(self.page+1)*self.per_page]:
            member=guild.get_member(row['staff_id']) if guild else None
            name=member.display_name if member else f"Departed member ({row['staff_id']})"
            if member and member.bot: continue
            lines.append(f"**{name}** — {row['claims']} claims · {row['resolved']} resolved · {row['assigned']} assigned")
        return discord.Embed(title=f'Staff leaderboard · page {self.page+1}',description='\n'.join(lines) or 'No staff activity recorded.',color=discord.Color.blurple())
class BoardButton(discord.ui.Button):
    def __init__(self,label,delta,disabled=False):super().__init__(label=label,style=discord.ButtonStyle.secondary,disabled=disabled);self.delta=delta
    async def callback(self,i):
        view=self.view
        if i.user.id!=view.owner_id:return await i.response.send_message('Only the requester can page this leaderboard.',ephemeral=True)
        view.page=max(0,min(view.page+self.delta,max(0,(len(view.rows)-1)//view.per_page)));view.refresh()
        await i.response.edit_message(embed=await view.render(),view=view)
class Leaderboard(commands.Cog):
    def __init__(self,bot):self.bot=bot
    @app_commands.command(name='staff-leaderboard',description='Paginated staff ticket leaderboard')
    async def leaderboard(self,i):
        if not await is_staff_user(self.bot,i.user):return await i.response.send_message('Staff only.',ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        ids=await self.bot.db.all('SELECT staff_id FROM staff UNION SELECT staff_id FROM claims')
        rows=[]
        for item in ids:
            sid=item['staff_id'];member=i.guild.get_member(sid)
            if member and member.bot:continue
            claimed=await self.bot.db.claim_count(sid)
            t=await self.bot.db.one("SELECT SUM(CASE WHEN status='Resolved' THEN 1 ELSE 0 END) resolved,SUM(CASE WHEN status NOT IN ('Resolved','Closed','Archived') THEN 1 ELSE 0 END) assigned FROM tickets WHERE claimed_by=?",(sid,))
            rows.append({'staff_id':sid,'claims':claimed,'resolved':(t or {}).get('resolved') or 0,'assigned':(t or {}).get('assigned') or 0})
        rows.sort(key=lambda x:(-x['claims'],-x['resolved'],x['staff_id']))
        view=BoardView(self.bot,i.guild.id,rows);view.owner_id=i.user.id
        await i.followup.send(embed=await view.render(),view=view,ephemeral=True)
async def setup(bot):await bot.add_cog(Leaderboard(bot))

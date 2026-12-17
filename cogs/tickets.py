import discord, logging
from discord import app_commands
from discord.ext import commands
from config import Config
from utils.embeds import panel_embed, ticket_embed
from utils.permissions import is_staff_user, can_manage, is_owner
from utils.sellauth import SellAuthClient, SellAuthError
from utils.transcript import save_transcript

CATS={'Product Not Received':'order','Replacement':'replace','Support':'support'}

def ticket_overwrites(guild, opener, include_roles=True):
    ow={guild.default_role:discord.PermissionOverwrite(view_channel=False)}
    ow[opener]=discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True,attach_files=True,embed_links=True)
    if include_roles:
        for rid in Config.staff_role_ids:
            role=guild.get_role(rid)
            if role: ow[role]=discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True)
    return ow

def log_channel(bot): return bot.get_channel(Config.log_channel_id) if Config.log_channel_id else None

async def log_event(bot,event,ticket_no=None,actor='',detail=''):
    await bot.db.log(event,ticket_no,actor,detail)
    ch=log_channel(bot)
    if ch:
        try: await ch.send(f'**{event}** · '+(f'HOLY-{ticket_no:04d}' if ticket_no else 'system')+f' · actor `{actor}`'+(f' · {detail}' if detail else ''))
        except discord.HTTPException: logging.getLogger(__name__).warning('Could not post audit event %s',event)

async def apply_claim_permissions(bot, channel, staff_member, ticket, category):
    guild=channel.guild
    await channel.edit(category=category,sync_permissions=False)
    for rid in set(Config.staff_role_ids) | set(await bot.db.staff_roles()):
        role=guild.get_role(rid)
        if role: await channel.set_permissions(role,overwrite=discord.PermissionOverwrite(view_channel=False))
    for member in list(guild.members):
        if member.id==ticket['opener_id'] or member.id==staff_member.id: continue
        if await is_staff_user(bot,member):
            await channel.set_permissions(member,overwrite=discord.PermissionOverwrite(view_channel=False))
    for uid in set(Config.owner_ids) | set(await bot.db.owners()):
        owner=guild.get_member(uid)
        if owner: await channel.set_permissions(owner,view_channel=True,send_messages=True,read_message_history=True)
    opener=guild.get_member(ticket['opener_id'])
    if opener: await channel.set_permissions(opener,view_channel=True,send_messages=True,read_message_history=True)
    await channel.set_permissions(staff_member,view_channel=True,send_messages=True,read_message_history=True)

async def make_ticket(inter,cat,invoice=None):
    guild=inter.guild
    if not guild: return await inter.response.send_message('Tickets can only be opened in a server.',ephemeral=True)
    await inter.response.defer(ephemeral=True,thinking=True)
    verified=None
    if cat!='Support':
        try: verified=await SellAuthClient(inter.client.http_session).verify(invoice,inter.user.id,replacement=cat=='Replacement',db=inter.client.db)
        except SellAuthError as exc: return await inter.followup.send(str(exc),ephemeral=True)
        await log_event(inter.client,'invoice_verified',actor=inter.user.id,detail=f'{verified["invoice_id"]} · {verified["status"]}')
    existing=await inter.client.db.list_tickets("WHERE opener_id=? AND category=? AND ifnull(invoice_id,'')=ifnull(?,'') AND status NOT IN ('Closed','Archived')",(inter.user.id,cat,invoice or ''))
    if existing:return await inter.followup.send(f"You already have an active ticket: <#{existing[0]['channel_id']}>",ephemeral=True)
    overwrites=ticket_overwrites(guild,inter.user)
    for uid in set(Config.owner_ids) | set(await inter.client.db.owners()):
        member=guild.get_member(uid)
        if member: overwrites[member]=discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True)
    for rid in await inter.client.db.staff_roles():
        role=guild.get_role(rid)
        if role:overwrites[role]=discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True)
    slug=''.join(c.lower() if c.isalnum() else '-' for c in inter.user.name)[:30].strip('-') or 'customer'
    try: channel=await guild.create_text_channel(f'{CATS[cat]}-{slug}',overwrites=overwrites,reason='HOLY BOOSTS ticket')
    except discord.HTTPException:return await inter.followup.send('Unable to create a ticket channel. Contact staff.',ephemeral=True)
    n=await inter.client.db.create_ticket(channel.id,guild.id,inter.user.id,inter.user.display_name,cat,verified['invoice_id'] if verified else '',verified['product'] if verified else '',verified['status'] if verified else '')
    if n is None:
        await channel.delete();return await inter.followup.send('An active duplicate ticket already exists.',ephemeral=True)
    t=await inter.client.db.ticket(n)
    await channel.send(content=inter.user.mention,embed=ticket_embed(t),view=TicketActions())
    await log_event(inter.client,'created',n,inter.user.id,cat)
    await inter.followup.send(f'Your ticket is open: {channel.mention}',ephemeral=True)

class InvoiceModal(discord.ui.Modal):
    def __init__(self,category):
        super().__init__(title='Open '+category+' ticket');self.category=category
        self.inv=discord.ui.TextInput(label='SellAuth Invoice ID',required=True,max_length=120);self.add_item(self.inv)
    async def on_submit(self,i): await make_ticket(i,self.category,str(self.inv.value).strip())

class DepartmentSelect(discord.ui.Select):
    def __init__(self):
        super().__init__(placeholder='Choose a support department…',custom_id='holyboosts:department:v1',options=[discord.SelectOption(label='Product Not Received',description='Paid order not delivered',value='Product Not Received',emoji='🛍️'),discord.SelectOption(label='Replacement',description='Request eligible replacement',value='Replacement',emoji='🔄'),discord.SelectOption(label='Support',description='General questions and other assistance.',value='Support',emoji='💬')])
    async def callback(self,i):
        cat=self.values[0]
        if cat=='Support': await make_ticket(i,cat)
        else: await i.response.send_modal(InvoiceModal(cat))
class PanelView(discord.ui.View):
    def __init__(self):super().__init__(timeout=None);self.add_item(DepartmentSelect())

class TicketActions(discord.ui.View):
    def __init__(self):super().__init__(timeout=None)
    @discord.ui.button(label='Close Ticket',style=discord.ButtonStyle.danger,custom_id='holyboosts:close:v1',emoji='🔒')
    async def close(self,i,b):
        t=await i.client.db.by_channel(i.channel.id)
        if not t:return await i.response.send_message('Ticket record not found.',ephemeral=True)
        if i.user.id!=t['opener_id'] and not await can_manage(i.client,i.user):return await i.response.send_message('Only the customer, staff, or owner can close this ticket.',ephemeral=True)
        await i.response.send_message('Confirm ticket closure?',view=CloseConfirm(t['ticket_no']),ephemeral=True)
    @discord.ui.button(label='Claim Ticket',style=discord.ButtonStyle.primary,custom_id='holyboosts:claim:v1',emoji='🙋')
    async def claim(self,i,b): await do_claim(i)
    @discord.ui.button(label='Mark Resolved',style=discord.ButtonStyle.success,custom_id='holyboosts:resolve:v1',emoji='✅')
    async def resolve(self,i,b):
        if not await is_staff_user(i.client,i.user):return await i.response.send_message('Staff only.',ephemeral=True)
        t=await i.client.db.by_channel(i.channel.id)
        if not t:return await i.response.send_message('Ticket not found.',ephemeral=True)
        await i.client.db.update(t['ticket_no'],status='Resolved',resolved_by=i.user.id)
        await log_event(i.client,'resolved',t['ticket_no'],i.user.id);await refresh(i)
        await i.response.send_message('Ticket marked resolved.',ephemeral=True)
    @discord.ui.button(label='View Invoice',style=discord.ButtonStyle.secondary,custom_id='holyboosts:invoice:v1',emoji='🧾')
    async def invoice(self,i,b):
        if not await is_staff_user(i.client,i.user):return await i.response.send_message('Staff only.',ephemeral=True)
        t=await i.client.db.by_channel(i.channel.id); inv=await i.client.db.invoice(t['invoice_id']) if t and t['invoice_id'] else None
        if inv:
            embed=discord.Embed(title='Verified SellAuth invoice',description='The documented invoice response does not define a customer invoice URL. Open this invoice in the SellAuth dashboard; no link is fabricated.',color=discord.Color.blurple())
            embed.add_field(name='Invoice ID',value=f"`{inv['invoice_id']}`",inline=False);embed.add_field(name='Status',value=f"`{inv['status']}`");embed.add_field(name='Email',value=inv['email'] or 'Not provided');embed.add_field(name='Product',value=inv['product'] or 'Not provided',inline=False)
            try:
                import json
                data=json.loads(inv['payload']);embed.add_field(name='Paid',value=f"{data.get('paid') or 'Not provided'} {data.get('currency') or ''}")
            except Exception:pass
            await i.response.send_message(embed=embed,ephemeral=True)
        else: await i.response.send_message('No verified invoice record stored.',ephemeral=True)

async def do_claim(i):
    if not await is_staff_user(i.client,i.user):return await i.response.send_message('Staff only.',ephemeral=True)
    t=await i.client.db.by_channel(i.channel.id)
    if not t:return await i.response.send_message('Ticket not found.',ephemeral=True)
    if not await i.client.db.available(i.user.id):return await i.response.send_message('You are marked unavailable.',ephemeral=True)
    category=await i.client.db.staff_category(i.user.id)
    if not category:return await i.response.send_message('Set your staff category with /set-staff-category before claiming.',ephemeral=True)
    dest=i.guild.get_channel(category)
    if dest is None:return await i.response.send_message('Your configured staff category no longer exists.',ephemeral=True)
    if not await i.client.db.claim(t['ticket_no'],i.user.id,i.user.display_name):return await i.response.send_message('This ticket has already been claimed by another staff member.',ephemeral=True)
    await i.response.defer(ephemeral=True,thinking=True)
    try:await apply_claim_permissions(i.client,i.channel,i.user,t,dest)
    except discord.HTTPException:
        logging.exception('Claim permissions failed')
        return await i.followup.send('Claim was recorded but channel permissions could not be fully updated; contact an owner.',ephemeral=True)
    await log_event(i.client,'claimed',t['ticket_no'],i.user.id);await refresh(i);await i.followup.send('Ticket claimed.',ephemeral=True)

class RateView(discord.ui.View):
    def __init__(self,bot,ticket_no,user_id):super().__init__(timeout=86400);self.bot=bot;self.ticket_no=ticket_no;self.user_id=user_id
    async def rate(self,i,score):
        if i.user.id!=self.user_id:return await i.response.send_message('This rating prompt belongs to another customer.',ephemeral=True)
        await self.bot.db.set_rating(self.ticket_no,self.user_id,score)
        await log_event(self.bot,'rated',self.ticket_no,self.user_id,str(score))
        for child in self.children:child.disabled=True
        await i.response.edit_message(content=f'Thank you for rating your support experience {"⭐"*score}.',view=self)
    @discord.ui.button(label='1 ⭐',style=discord.ButtonStyle.secondary)
    async def one(self,i,b):await self.rate(i,1)
    @discord.ui.button(label='2 ⭐',style=discord.ButtonStyle.secondary)
    async def two(self,i,b):await self.rate(i,2)
    @discord.ui.button(label='3 ⭐',style=discord.ButtonStyle.secondary)
    async def three(self,i,b):await self.rate(i,3)
    @discord.ui.button(label='4 ⭐',style=discord.ButtonStyle.secondary)
    async def four(self,i,b):await self.rate(i,4)
    @discord.ui.button(label='5 ⭐',style=discord.ButtonStyle.secondary)
    async def five(self,i,b):await self.rate(i,5)

class CloseConfirm(discord.ui.View):
    def __init__(self,n):super().__init__(timeout=60);self.n=n
    @discord.ui.button(label='Confirm close',style=discord.ButtonStyle.danger)
    async def yes(self,i,b):
        await i.response.defer(ephemeral=True,thinking=True)
        t=await i.client.db.ticket(self.n)
        channel=i.client.get_channel(t['channel_id'])
        if not channel:return await i.followup.send('Ticket channel no longer exists.',ephemeral=True)
        msgs=[m async for m in channel.history(limit=None,oldest_first=True)]
        try:
            path=await save_transcript(t,msgs,Config.transcript_path);await i.client.db.save_transcript(self.n,path)
            await log_event(i.client,'transcript_generated',self.n,i.user.id,path)
        except Exception:
            logging.exception('Transcript generation failed');return await i.followup.send('Could not generate transcript; ticket left open.',ephemeral=True)
        customer=i.client.get_user(t['opener_id'])
        if customer is None:
            try:customer=await i.client.fetch_user(t['opener_id'])
            except discord.HTTPException:customer=None
        dm_ok=False
        if customer:
            try:await customer.send(f'Ticket HOLY-{self.n:04d} has been closed. Please rate your experience:',view=RateView(i.client,self.n,t['opener_id']),file=discord.File(path));dm_ok=True
            except discord.HTTPException:pass
        if not dm_ok:
            lc=log_channel(i.client)
            if lc:
                try:await lc.send(f'Could not DM customer transcript or rating prompt for HOLY-{self.n:04d}; DMs may be disabled.',file=discord.File(path))
                except discord.HTTPException:pass
            else:await log_event(i.client,'customer_dm_failed',self.n,i.user.id,'DMs disabled/unavailable; transcript stored locally')
        await i.client.db.update(self.n,status='Closed',closer_id=i.user.id)
        await log_event(i.client,'closed',self.n,i.user.id)
        await i.followup.send('Ticket closed; transcript saved and customer DM/rating prompt attempted.',ephemeral=True)
        try:await channel.delete(reason=f'Closed by {i.user}')
        except discord.HTTPException:pass
    @discord.ui.button(label='Cancel',style=discord.ButtonStyle.secondary)
    async def no(self,i,b):await i.response.edit_message(content='Closure cancelled.',view=None)

async def refresh(i):
    t=await i.client.db.by_channel(i.channel.id)
    if not t:return
    async for m in i.channel.history(limit=30):
        if m.author==i.client.user and m.embeds:
            try:await m.edit(embed=ticket_embed(t),view=TicketActions())
            except discord.HTTPException:pass
            return

class TicketCog(commands.Cog):
    def __init__(self,bot):self.bot=bot
    @app_commands.command(name='ticket-queue',description='List unclaimed open tickets')
    async def queue(self,i):
        if not await is_staff_user(self.bot,i.user):return await i.response.send_message('Staff only.',ephemeral=True)
        tickets=await self.bot.db.list_tickets("WHERE claimed_by IS NULL AND status NOT IN ('Closed','Archived')")
        await i.response.send_message('\n'.join(f"HOLY-{t['ticket_no']:04d} · {t['category']} · <#{t['channel_id']}>" for t in tickets[:25]) or 'Queue is empty.',ephemeral=True)
    @app_commands.command(name='ticket-info',description='Show current ticket details')
    async def info(self,i):
        t=await self.bot.db.by_channel(i.channel.id)
        if not t:return await i.response.send_message('This is not a ticket channel.',ephemeral=True)
        if i.user.id!=t['opener_id'] and not await can_manage(self.bot,i.user):return await i.response.send_message('Customer or staff only.',ephemeral=True)
        await i.response.send_message(embed=ticket_embed(t),ephemeral=True)
    @app_commands.command(name='ticket-reopen',description='Reopen a closed ticket')
    async def reopen(self,i,ticket_number:int):
        if not await is_staff_user(self.bot,i.user):return await i.response.send_message('Staff only.',ephemeral=True)
        t=await self.bot.db.ticket(ticket_number)
        if not t:return await i.response.send_message('Ticket not found.',ephemeral=True)
        guild=i.guild
        if guild.id!=t['guild_id']:return await i.response.send_message('Ticket belongs to another server.',ephemeral=True)
        channel=guild.get_channel(t['channel_id'])
        if not channel:
            member=guild.get_member(t['opener_id'])
            if not member:return await i.response.send_message('Customer has left this server; cannot restore channel access.',ephemeral=True)
            overwrites=ticket_overwrites(guild,member)
            for uid in set(Config.owner_ids) | set(await self.bot.db.owners()):
                m=guild.get_member(uid)
                if m:overwrites[m]=discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True)
            for rid in await self.bot.db.staff_roles():
                role=guild.get_role(rid)
                if role:overwrites[role]=discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True)
            try:
                channel=await guild.create_text_channel(f"ticket-{ticket_number:04d}",overwrites=overwrites,reason=f'Reopen HOLY-{ticket_number:04d}')
                await channel.send(content=member.mention,embed=ticket_embed(t),view=TicketActions())
            except discord.HTTPException:return await i.response.send_message('Could not recreate ticket channel.',ephemeral=True)
            await self.bot.db.update(ticket_number,channel_id=channel.id)
        if t['status']=='Closed':await self.bot.db.update(ticket_number,status='Open',closer_id=None)
        await log_event(self.bot,'reopened',ticket_number,i.user.id, f'<#{channel.id}>')
        await i.response.send_message(f'Ticket reopened: {channel.mention}',ephemeral=True)
    @app_commands.command(name='ticket-transfer',description='Transfer ticket assignment to staff member')
    async def transfer(self,i,staff:discord.Member):
        if not await is_staff_user(self.bot,i.user):return await i.response.send_message('Staff only.',ephemeral=True)
        t=await self.bot.db.by_channel(i.channel.id)
        if not t:return await i.response.send_message('This is not a ticket channel.',ephemeral=True)
        if not await is_staff_user(self.bot,staff):return await i.response.send_message('Target must be configured staff.',ephemeral=True)
        category=await self.bot.db.staff_category(staff.id);dest=i.guild.get_channel(category) if category else None
        if not category or not dest:return await i.response.send_message('Target staff member must configure a valid staff category.',ephemeral=True)
        if not await self.bot.db.transfer(t['ticket_no'],staff.id,staff.display_name):return await i.response.send_message('Could not transfer ticket.',ephemeral=True)
        try:await apply_claim_permissions(i.client,i.channel,staff,t,dest)
        except discord.HTTPException:return await i.response.send_message('Assignment updated but permissions failed; contact an owner.',ephemeral=True)
        await log_event(self.bot,'transferred',t['ticket_no'],i.user.id,str(staff.id));await refresh(i)
        await i.response.send_message(f'Transferred to {staff.mention}.',ephemeral=True)
    @app_commands.command(name='ticket-claim',description='Claim this ticket')
    async def slash_claim(self,i):await do_claim(i)
    @app_commands.command(name='ticket-close',description='Close this ticket')
    async def slash_close(self,i):
        t=await self.bot.db.by_channel(i.channel.id)
        if not t:return await i.response.send_message('This is not a ticket channel.',ephemeral=True)
        if i.user.id!=t['opener_id'] and not await can_manage(self.bot,i.user):return await i.response.send_message('Customer or staff only.',ephemeral=True)
        await i.response.send_message('Confirm ticket closure?',view=CloseConfirm(t['ticket_no']),ephemeral=True)
    @app_commands.command(name='ticket-setup',description='Check ticket bot configuration')
    async def setup_cmd(self,i):
        if not await is_staff_user(self.bot,i.user):return await i.response.send_message('Staff only.',ephemeral=True)
        roles=sorted(set(Config.staff_role_ids)|set(await self.bot.db.staff_roles()))
        await i.response.send_message(f'Ready. Staff roles: {", ".join(f"<@&{x}>" for x in roles) or "none"}. Set a claim destination via /set-staff-category, then publish via /ticketpanel.',ephemeral=True)

async def setup(bot):await bot.add_cog(TicketCog(bot))
def register_persistent_views(bot):bot.add_view(PanelView());bot.add_view(TicketActions())

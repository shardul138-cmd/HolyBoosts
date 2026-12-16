import asyncio,html
from types import SimpleNamespace
import pytest
from database import Database
from utils.transcript import render_transcript
from utils.emojis import EmojiManager
from utils.sellauth import SellAuthClient,SellAuthError
@pytest.mark.asyncio
async def test_db_persistence_numbers_claim_atomic_reset_replace(tmp_path):
 p=str(tmp_path/'x.db');d=Database(p);await d.open()
 n=await d.create_ticket(1,1,11,'A','Support');assert n==1
 assert await d.claim(n,21,'Staff')
 assert await d.claim(n,21,'Staff') and await d.claim_count(21)==1
 assert not await d.claim(1,22,'Other')
 await d.reset_claims(21);assert await d.claim_count(21)==0
 assert await d.mark_replaced('inv',21,n);assert not await d.mark_replaced('inv',22,n)
 await d.close();d=Database(p);await d.open();assert (await d.ticket(1))['ticket_no']==1
 assert await d.replaced('inv');assert await d.create_ticket(2,1,12,'B','Support')==2
 await d.close()
def test_transcript_escapes_xss():
 msg=SimpleNamespace(author=SimpleNamespace(id=5,display_name='<img src=x onerror=alert(1)>',name='bad'),content='<script>alert(1)</script>',created_at=None,attachments=[],embeds=[])
 out=render_transcript({'ticket_no':2,'opener_id':5,'category':'<script>','invoice_id':'','status':'Open'},[msg]);assert '<script>' not in out and '&lt;script&gt;' in out and '&lt;img' in out
def test_emoji_fallback():assert EmojiManager()['speechbubble']=='💬' and EmojiManager()['nonesuch']=='✨'
@pytest.mark.asyncio
async def test_sell_auth_status_and_replacement():
 class Resp:
  def __init__(self,d):self.status=200;self.d=d
  async def __aenter__(self):return self
  async def __aexit__(self,*a):pass
  async def json(self):return self.d
 class Session:
  def __init__(self,d):self.d=d
  def get(self,*a,**k):return Resp(self.d)
 inv={'id':1,'status':'completed','email':'x@y.z','customer':{'discord_id':'123'},'items':[{'product':{'name':'Boost'}}]}
 c=SellAuthClient(Session(inv),'key','1');assert (await c.verify('1',123))['product']=='Boost'
 inv['status']='pending'
 with pytest.raises(SellAuthError):await SellAuthClient(Session(inv),'key','1').verify('1',123)
 inv['status']='completed'; inv['customer']['discord_id']='456'
 with pytest.raises(SellAuthError):await SellAuthClient(Session(inv),'key','1').verify('1',123)

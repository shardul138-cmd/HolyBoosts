import asyncio
from types import SimpleNamespace
import pytest
from database import Database
from utils.permissions import is_staff
from utils.sellauth import SellAuthClient, SellAuthError
from utils.transcript import render_transcript
from utils.emojis import EmojiManager

@pytest.mark.asyncio
async def test_restart_persistence_sequential_numbering_and_reopen_claim(tmp_path):
    path=str(tmp_path/'persist.db'); db=Database(path); await db.open()
    first=await db.create_ticket(1,9,100,'Customer','Support'); assert first==1
    await db.set_category(20,30); await db.toggle_available(20)
    assert await db.claim(first,20,'Agent'); assert await db.claim_count(20)==1
    await db.update(first,status='Closed'); await db.update(first,status='Open',closer_id=None)
    assert await db.claim(first,20,'Agent') and await db.claim_count(20)==1
    await db.close(); db=Database(path); await db.open()
    assert (await db.ticket(first))['status']=='Open'
    assert await db.staff_category(20)==30 and not await db.available(20)
    assert await db.create_ticket(2,9,101,'Second','Support')==2
    await db.close()

@pytest.mark.asyncio
async def test_concurrent_claim_race_only_one_assignment_wins(tmp_path):
    db=Database(str(tmp_path/'race.db')); await db.open(); n=await db.create_ticket(1,1,1,'x','Support')
    outcomes=await asyncio.gather(db.claim(n,10,'A'),db.claim(n,11,'B'))
    assert sorted(outcomes)==[False,True]
    rows=await db.all('SELECT * FROM claims'); assert len(rows)==1
    assert (await db.ticket(n))['claimed_by'] in (10,11)
    await db.close()

@pytest.mark.asyncio
async def test_reset_preserves_claim_history_and_assignment(tmp_path):
    db=Database(str(tmp_path/'reset.db')); await db.open(); n=await db.create_ticket(1,1,1,'x','Support')
    assert await db.claim(n,7,'agent'); assert await db.claim_count(7)==1
    await db.reset_claims(7)
    assert await db.claim_count(7)==0
    assert len(await db.all('SELECT * FROM claims WHERE staff_id=7'))==1
    assert (await db.ticket(n))['claimed_by']==7
    # A later, distinct assignment adds one claim after the baseline offset.
    await db.transfer(n,8,'other'); await db.transfer(n,7,'agent')
    assert await db.claim_count(7)==1
    await db.close()

@pytest.mark.asyncio
async def test_global_replacement_unique_across_tickets(tmp_path):
    db=Database(str(tmp_path/'replace.db')); await db.open()
    assert await db.mark_replaced('global-invoice',1,1)
    assert not await db.mark_replaced('global-invoice',2,2)
    assert await db.replaced('global-invoice')
    await db.close()

class Response:
    def __init__(self,status,payload=None): self.status=status; self.payload=payload or {}
    async def __aenter__(self): return self
    async def __aexit__(self,*args): pass
    async def json(self): return self.payload
class Session:
    def __init__(self,response): self.response=response; self.urls=[]
    def get(self,url,**kwargs): self.urls.append(url); return self.response

@pytest.mark.asyncio
async def test_sellauth_valid_unpaid_refunded_404_mismatch_and_replaced(tmp_path):
    base={'id':5,'unique_id':'uniq-5','status':'completed','email':'buyer@example.test','customer':{'discord_id':'42'},'items':[{'product':{'name':'Boost'}}]}
    db=Database(str(tmp_path/'invoice.db')); await db.open()
    data=await SellAuthClient(Session(Response(200,base)),'key','shop').verify('5',42,db=db)
    assert data['invoice_id']=='uniq-5' and data['product']=='Boost'
    for status in ('pending','refunded'):
        payload={**base,'status':status}
        with pytest.raises(SellAuthError): await SellAuthClient(Session(Response(200,payload)),'key','shop').verify('5',42)
    with pytest.raises(SellAuthError,match='different Discord'):
        await SellAuthClient(Session(Response(200,base)),'key','shop').verify('5',99)
    await db.mark_replaced('5',3)
    with pytest.raises(SellAuthError,match='already been marked'):
        await SellAuthClient(Session(Response(200,base)),'key','shop').verify('5',42,replacement=True,db=db)
    client=SellAuthClient(Session(Response(404)),'key','shop')
    with pytest.raises(SellAuthError,match='not found'): await client.verify('missing',42)
    await db.close()

def test_permission_roles_and_transcript_xss_and_emoji_fallback():
    from config import Config
    Config.owner_ids.add(1); Config.staff_role_ids.add(77)
    owner=SimpleNamespace(id=1,roles=[])
    staff=SimpleNamespace(id=2,roles=[SimpleNamespace(id=77)])
    customer=SimpleNamespace(id=3,roles=[])
    assert is_staff(owner) and is_staff(staff) and not is_staff(customer)
    message=SimpleNamespace(author=SimpleNamespace(id=3,display_name='<script>alert(1)</script>',name='bad'),content='<img src=x onerror=alert(1)>',created_at=None,attachments=[SimpleNamespace(url='https://example.test/?x="',filename='<x>.txt')],embeds=[])
    rendered=render_transcript({'ticket_no':8,'opener_id':3,'category':'<script>','invoice_id':'','status':'Open'},[message])
    assert '<script>' not in rendered and '<img src=x' not in rendered and '&lt;script&gt;' in rendered and '&lt;img' in rendered
    assert EmojiManager()['speechbubble']=='💬' and EmojiManager()['unknown']=='✨'

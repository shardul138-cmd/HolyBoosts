import asyncio,logging
from urllib.parse import quote
from config import Config
class SellAuthError(Exception):pass
class SellAuthClient:
 def __init__(self,session,key=None,shop=None):self.session=session;self.key=key or Config.sellauth_api_key;self.shop=str(shop or Config.sellauth_shop_id)
 async def get_invoice(self,i):
  if not self.key or not self.shop:raise SellAuthError('SellAuth is not configured. Contact staff.')
  url=f'https://api.sellauth.com/v1/shops/{quote(self.shop,safe="")}/invoices/{quote(str(i),safe="")}'
  for attempt in range(3):
   try:
    async with self.session.get(url,headers={'Authorization':'Bearer '+self.key}) as r:
     if r.status==404:raise SellAuthError('Invoice not found. Check the invoice ID and try again.')
     if r.status in (401,403):raise SellAuthError('SellAuth verification is unavailable. Contact staff.')
     if r.status>=500:raise RuntimeError('SellAuth server error')
     if r.status>=400:raise SellAuthError('SellAuth could not verify this invoice.')
     return await r.json()
   except SellAuthError:raise
   except Exception as e:
    if attempt==2:logging.getLogger(__name__).warning('SellAuth request failed (%s)',type(e).__name__);raise SellAuthError('SellAuth timed out or is temporarily unavailable. Please try again later.') from None
    await asyncio.sleep(.3*(attempt+1))
 async def verify(self,i,did,replacement=False,db=None):
  inv=await self.get_invoice(i);status=str(inv.get('status','')).lower()
  if status not in ('completed','paid'):raise SellAuthError(f'Invoice is not paid/completed (current status: {status or "unknown"}).')
  cust=inv.get('customer') or {};discordid=cust.get('discord_id') or inv.get('discord_id')
  if discordid is not None and str(discordid)!=str(did):raise SellAuthError('This invoice is linked to a different Discord account.')
  if replacement and db and await db.replaced(str(i)):raise SellAuthError('This invoice has already been marked as replaced. If you need further assistance, please contact support using a new valid order/invoice.')
  products=[]
  for x in inv.get('items') or []:products.append(x.get('custom_name') or (x.get('product') or {}).get('name') or x.get('name') or 'Unknown product')
  data={'invoice_id':str(inv.get('unique_id') or inv.get('id') or i),'email':inv.get('email') or cust.get('email'),'discord_id':discordid,'product':', '.join(products) or 'Unknown product','status':status,'payload':inv}
  if db:await db.save_invoice(data['invoice_id'],data['email'],discordid,data['product'],status,inv)
  return data
 def invoice_url(self,inv):return None

import discord
PURPLE=discord.Color.from_rgb(151,90,205)
def panel_embed():
 e=discord.Embed(title='HOLY BOOSTS Support Center',description='Welcome to HOLY BOOSTS Support. Choose a department below.',color=PURPLE)
 for n,v in [('🛍️ Product Not Received','For completed orders where the product was not delivered.'),('🔄 Replacement','Request a replacement for an eligible product.'),('💬 Support','General questions and other assistance.'),('Before opening','Have your SellAuth invoice ID ready. Submit genuine issues only, allow the team to review, and do not open duplicate tickets.')]:e.add_field(name=n,value=v,inline=False)
 return e
def ticket_embed(t):
 e=discord.Embed(title={'Product Not Received':'Order Support Request','Replacement':'Replacement Request','Support':'General Support Request'}.get(t['category'],'Support Request'),color=PURPLE)
 for k,v,_ in [('Customer',f"<@{t['opener_id']}>",'x'),('Discord ID',str(t['opener_id']),'x'),('Invoice ID',t.get('invoice_id') or 'Not required','x'),('Product',t.get('product') or '—','x'),('Invoice Status',t.get('invoice_status') or '—','x'),('Ticket Number',f"HOLY-{t['ticket_no']:04d}",'x'),('Creation Date',t.get('created_at') or '—','x'),('Staff Status',t.get('staff_status') or 'Unclaimed','x'),('Replacement Status','Replaced' if t.get('replaced') else 'Not marked','x'),('Category',t['category'],'x')]:e.add_field(name=k,value=v,inline=True)
 e.set_footer(text='Unclaimed queue: /ticket-queue');return e

from html import escape
from pathlib import Path
def render_transcript(ticket,messages):
 esc=lambda x:escape(str(x or ''),quote=True);rows=[]
 for m in messages:
  a=m.author;ts=getattr(m,'created_at',None);content=esc(getattr(m,'content','')).replace('\n','<br>')
  att=''.join('<li><a rel="noreferrer" href="'+esc(x.url)+'">'+esc(x.filename)+'</a></li>' for x in getattr(m,'attachments',[]))
  emb=''.join('<blockquote>'+esc(getattr(x,'title',''))+' '+esc(getattr(x,'description',''))+'</blockquote>' for x in getattr(m,'embeds',[]))
  cls='staff' if getattr(a,'id',None)==ticket.get('claimed_by') else 'customer'
  rows.append('<article class="'+cls+'"><header>'+esc(getattr(a,'display_name',getattr(a,'name','Unknown')))+' <small>'+esc(getattr(a,'id',''))+' · '+esc(ts.isoformat() if ts else '')+'</small></header><div>'+content+emb+'<ul>'+att+'</ul></div></article>')
 return '<!doctype html><html><head><meta charset="utf-8"><title>HOLY ticket</title><style>body{background:#111217;color:#eee;font:15px system-ui;margin:0}.wrap{max-width:980px;margin:auto;padding:28px}.head{background:#1b1b24;padding:22px;border-radius:12px;border-left:5px solid #9b59d0}article{padding:14px;margin:12px 0;background:#1a1b22;border-radius:9px;border-left:3px solid #777}.staff{border-color:#a66bea}.customer{border-color:#55a7ff}small{color:#aaa}a{color:#9c7bff}</style></head><body><main class="wrap"><section class="head"><h1>HOLY BOOSTS · Ticket #'+esc(ticket.get('ticket_no'))+'</h1><p>Invoice: '+esc(ticket.get('invoice_id'))+' · Category: '+esc(ticket.get('category'))+' · Claimed: '+esc(ticket.get('claimed_name'))+' · Status: '+esc(ticket.get('status'))+' · Closer: '+esc(ticket.get('closer_id'))+'</p></section>'+''.join(rows)+'</main></body></html>'
async def save_transcript(ticket,messages,path):
 p=Path(path);p.mkdir(parents=True,exist_ok=True);f=p/f"HOLY-{int(ticket['ticket_no']):04d}.html";f.write_text(render_transcript(ticket,messages),encoding='utf-8');return str(f)

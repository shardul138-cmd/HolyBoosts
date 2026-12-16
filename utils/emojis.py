import logging
FALLBACK=dict(speechbubble='💬',star='⭐',support='🛟',ticket='🎟️',unlocked='🔓',user='👤',users='👥',verifiedbadge='✅',verifiedshield='🛡️',welcome='👋',xmark='❌',shoppingbag='🛍️',shoppingcart='🛒',sparkles='✨',invoice='🧾',live='🔴',locked='🔒',logo='✦',nametag='🏷️',notification='🔔',openbox='📦',pin='📌',question='❓',settings='⚙️',shop='🏪')
class EmojiManager:
 def __init__(self):self.map=FALLBACK.copy()
 async def load(self,g):
  try:
   if g:
    for e in g.emojis:
     if e.name in FALLBACK:self.map[e.name]=str(e)
  except Exception:logging.getLogger(__name__).exception('Emoji load failed')
 def __getitem__(self,k):return self.map.get(k,FALLBACK.get(k,'✨'))

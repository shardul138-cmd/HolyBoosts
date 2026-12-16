import os
def ids(k): return {int(x) for x in os.getenv(k,'').split(',') if x.strip().isdigit()}
class Config:
 token=os.getenv('DISCORD_TOKEN',''); guild_id=int(os.getenv('GUILD_ID','0') or 0)
 sellauth_api_key=os.getenv('SELLAUTH_API_KEY',''); sellauth_shop_id=os.getenv('SELLAUTH_SHOP_ID','')
 database_path=os.getenv('DATABASE_PATH','holyboosts.db'); transcript_path=os.getenv('TRANSCRIPT_PATH','transcripts')
 log_channel_id=int(os.getenv('LOG_CHANNEL_ID','0') or 0); owner_ids=ids('OWNER_IDS'); staff_role_ids=ids('STAFF_ROLE_IDS')
 banner_path='assets/banner.png'

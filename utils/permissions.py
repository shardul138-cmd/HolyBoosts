from config import Config

def is_staff(member):
    return member.id in Config.owner_ids or any(r.id in Config.staff_role_ids for r in getattr(member, 'roles', []))

async def is_staff_user(bot, member):
    if is_staff(member) or await is_owner(bot, member.id): return True
    roles = await bot.db.staff_roles()
    return any(r.id in roles for r in getattr(member, 'roles', []))

async def is_owner(bot, user_id):
    return user_id in Config.owner_ids or user_id in await bot.db.owners()

async def can_manage(bot, member):
    return await is_staff_user(bot, member)

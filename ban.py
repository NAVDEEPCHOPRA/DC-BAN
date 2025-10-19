# ff_check_bot.py
import asyncio
import time
from typing import Optional, Dict, Any
import requests
import discord
from discord.ext import commands

# ---------- CONFIG ----------
BOT_TOKEN = "MTQyMTc2NTUwODMxMDc2MTUzMg.G725PG.pwbD2-CsyUCF6jBd7EVh3qLJ-xC1ngr2LZlK8I"
GARNEA_CHECK_URL = "https://ff.garena.com/api/antihack/check_banned"
REQUEST_TIMEOUT = 10  # seconds
CACHE_TTL = 60        # seconds cache per UID

INTENTS = discord.Intents.default()
INTENTS.message_content = True
bot = commands.Bot(command_prefix="!", intents=INTENTS)

# ---------- simple in-memory cache ----------
_cache: Dict[str, Dict[str, Any]] = {}  # uid -> {"ts": float, "result": dict}

def _get_cached(uid: str) -> Optional[Dict[str, Any]]:
    entry = _cache.get(uid)
    if not entry:
        return None
    if time.time() - entry["ts"] > CACHE_TTL:
        _cache.pop(uid, None)
        return None
    return entry["result"]

def _set_cache(uid: str, result: Dict[str, Any]) -> None:
    _cache[uid] = {"ts": time.time(), "result": result}

def call_garena_check(uid: str) -> Dict[str, Any]:
    """Check UID via Garena API and normalize the result."""
    cached = _get_cached(uid)
    if cached:
        return cached

    params = {"lang": "en", "uid": uid}
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://ff.garena.com/en/support/",
        "x-requested-with": "B6FksShzIgjfrYImLpTsadjS86sddhFH",  # required for whitelist bypass
    }

    try:
        resp = requests.get(GARNEA_CHECK_URL, params=params, headers=headers, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        return {"status": "error", "raw": str(e)}

    if data.get("status") != "success":
        return {"status": "error", "raw": data, "reason": data.get("msg")}

    banned = data.get("data", {}).get("is_banned")
    period = data.get("data", {}).get("period")

    if banned == 1:
        result = {"status": "banned", "raw": data, "period": period}
    else:
        result = {"status": "not_banned", "raw": data, "period": period}

    _set_cache(uid, result)
    return result

# ---------- Discord command ----------
@bot.command(name="ffcheck", aliases=["ffcheak"])
@commands.cooldown(rate=1, per=10, type=commands.BucketType.user)
async def ffcheck(ctx: commands.Context, uid: str):
    """Check Free Fire UID ban status via official endpoint."""
    if not uid.isdigit():
        await ctx.reply("❌ UID must be numeric. Example: `!ffcheck 123456789`")
        return

    async with ctx.typing():
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(None, call_garena_check, uid)

    status = result.get("status")
    if status == "banned":
        period = result.get("period")
        await ctx.reply(f"⛔ UID `{uid}` is **BANNED** for {period} days.")
    elif status == "not_banned":
        await ctx.reply(f"✅ UID `{uid}` is **NOT banned** (active).")
    else:
        await ctx.reply(f"⚠️ Could not determine status for UID `{uid}`. Raw: {result.get('raw')}")

# ---------- Error handler ----------
@ffcheck.error
async def ffcheck_error(ctx: commands.Context, error):
    if isinstance(error, commands.CommandOnCooldown):
        await ctx.reply(f"⏳ This command is on cooldown. Try again in {error.retry_after:.1f}s.")
    else:
        await ctx.reply(f"❌ An error occurred: {error}")

# ---------- Bot ready ----------
@bot.event
async def on_ready():
    print(f"✅ Bot is online as {bot.user}")

if __name__ == "__main__":
    bot.run(BOT_TOKEN)

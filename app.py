import asyncio
import random
import re
from datetime import datetime, timezone, timedelta

from soroushthon import SoroushClient
from soroushthon.sessions import StringSession
from soroushthon.tl.functions.messages import (
    ImportChatInviteRequest,
    CheckChatInviteRequest,
    DeleteChatUserRequest,
)
from soroushthon.tl.functions.channels import LeaveChannelRequest
from soroushthon.tl.types import ChatInviteAlready, ChatInvite, Chat, Channel
from soroushthon.errors import FloodWaitError, RPCError

# ============================================================
# 🔑 سشن استرینگ — اینجا پیست کن
# ============================================================
SESSION_STRING = "1AwASaW0tc2VydmVyLnNwbHVzLmlyAbs-6bOK4BnrwsZQeSfRqi4v5zUN8r5DGgJDDuex96md5oHY_aN1aO270J55Keg5L3VAQmUPmeDr215MoO9IvNoP6NF9YOSiJFgT5n0zxHfS20G76nF5gUKfo-fJUzHMp8IIGMiEAMT00AZr1b9oiIVXwqYJ7hqUaCV5B3Pv1Vdk6SbCptNOLTpic9EXC5d4f7pCeVS8xZLWHsDUxyDBpv_n9DTFqfxgyqRFQ_qtH0GPl4raYmVoAfJO27bGusryeSO-j6BSB6gHSCgVW-Ezp3WVkY9b32p6HqhUfpZOYRTNE3FWg1WJAh5pbxW6oIhflY-yMv1moTERrQe9iedCO8J9"


# ============================================================
# 🔗 کانال‌های منبع
# ============================================================
SOURCE_LINKS = [
    "https://splus.ir/Linkv29",
    "https://splus.ir/Jahaneyan",
    "https://splus.ir/Parsyan_marbi200",
    "https://splus.ir/link_d",
]

# ============================================================
# 💬 متن‌های تبلیغ
# ============================================================
AD_MESSAGES = [
    "یه نگاهی بنداز ازونا گزاشتمااا😁",
    "اگه ازونا میخوای ببین اکانتمو😎",
    "ببین چی گزاشتممممم🙀",
    "رفتم یه چیزی گزاشتم برو ببین اکانتمو😁",
]

# ============================================================
# ⚙️ تنظیمات
# ============================================================
TEHRAN_OFFSET = timedelta(hours=3, minutes=30)
ACTIVE_START_HOUR = 8
ACTIVE_END_HOUR = 1
GROUPS_PER_SCAN = 5
SCAN_INTERVAL = 300
SEND_MIN = 60
SEND_MAX = 120
# ============================================================

if not SESSION_STRING or SESSION_STRING.strip() == "" or SESSION_STRING == "PASTE_YOUR_SESSION_STRING_HERE":
    raise SystemExit("❌ SESSION_STRING خالیه یا placeholder هست!")

client = SoroushClient(StringSession(SESSION_STRING.strip()))


def pick_message() -> str:
    return random.choice(AD_MESSAGES)


# ============================================================
# تشخیص گروه بسته
# ============================================================
CLOSED_PATTERNS = [
    "chat_write_forbidden",
    "chat_restricted",
    "can't write",
    "cannot write",
    "you can't write",
    "you cannot write",
    "write forbidden",
    "forbidden to write",
    "chat forbidden",
    "chat restricted",
    "admin required",
    "chat_admin_required",
]
CLOSED_CLASSES = [
    "ChatWriteForbidden",
    "ChatRestricted",
    "ChatAdminRequired",
]


def is_closed_error(err) -> bool:
    err_class = type(err).__name__
    if any(c in err_class for c in CLOSED_CLASSES):
        return True
    err_lower = str(err).lower()
    for p in CLOSED_PATTERNS:
        if p in err_lower:
            return True
    return False


# ============================================================
# زمان بدون کتابخونه
# ============================================================
def tehran_now() -> datetime:
    return datetime.now(timezone.utc) + TEHRAN_OFFSET


async def is_active_hour() -> bool:
    h = tehran_now().hour
    if ACTIVE_START_HOUR <= ACTIVE_END_HOUR:
        return ACTIVE_START_HOUR <= h < ACTIVE_END_HOUR
    return h >= ACTIVE_START_HOUR or h < ACTIVE_END_HOUR


def extract_invite_hash(link: str):
    part = re.sub(r"^https?://[^/]+/", "", link.strip()).split("?")[0]
    for prefix in ("joingroup/", "joinchat/", "+"):
        if prefix in part:
            return part.split(prefix)[-1] or None
    return part or None


# ============================================================
# لف دادن
# ============================================================
async def leave_entity(entity) -> bool:
    if entity is None:
        return False
    if isinstance(entity, Chat):
        try:
            me = await client.get_me()
            await client(DeleteChatUserRequest(chat_id=entity.id, user_id=me.id))
            return True
        except Exception:
            pass
    if isinstance(entity, Channel):
        try:
            await client(LeaveChannelRequest(entity))
            return True
        except Exception:
            pass
    try:
        await client.delete_dialog(entity)
        return True
    except Exception:
        pass
    return False


# ============================================================
# باز کردن کانال منبع
# ============================================================
async def resolve_source(link: str):
    key = extract_invite_hash(link)
    if not key:
        return None
    for name in [key, f"@{key}"]:
        try:
            entity = await client.get_entity(name)
            print(f"[منبع] «{link}» ← get_entity")
            return entity
        except Exception:
            pass
    try:
        info = await client(CheckChatInviteRequest(key))
        if isinstance(info, ChatInviteAlready):
            print(f"[منبع] «{link}» ← از قبل عضو")
            return info.chat
        if isinstance(info, ChatInvite):
            if getattr(info, "broadcast", False):
                print(f"[منبع] «{link}» ← کانال")
                return None
            result = await client(ImportChatInviteRequest(key))
            if result.chats:
                print(f"[منبع] «{link}» ← عضو شدیم")
                return result.chats[0]
    except Exception as e:
        print(f"[منبع] خطا «{link}»: {e}")
    print(f"[منبع] ❌ «{link}» باز نشد")
    return None


# ============================================================
# عضویت + تست
# ============================================================
async def join_and_verify(invite_hash: str) -> str:
    try:
        info = await client(CheckChatInviteRequest(invite_hash))
        if isinstance(info, ChatInviteAlready):
            return "already"
        if isinstance(info, ChatInvite):
            if getattr(info, "broadcast", False):
                return "channel"
            result = await client(ImportChatInviteRequest(invite_hash))
            if not result.chats:
                return "error"
            new_chat = result.chats[0]
        else:
            return "error"
    except FloodWaitError as e:
        wait = e.seconds + random.randint(5, 20)
        print(f"[⚠️ FloodWait عضویت] {wait}s")
        await asyncio.sleep(wait)
        return "flood_wait"
    except Exception as e:
        msg = str(e).lower()
        if any(w in msg for w in ("banned", "private", "invalid", "expired")):
            return "closed"
        print(f"[عضویت] ❌ «{invite_hash[:20]}»: {e}")
        return "error"

    title = getattr(new_chat, "title", "?")

    # ---- تست باز بودن با پیام ----
    test_msg = pick_message()
    try:
        await client.send_message(new_chat.id, test_msg)
        print(f"[عضویت] ✅ «{title[:30]}» + تست موفق")
        return "joined"

    except FloodWaitError as e:
        wait = e.seconds + random.randint(10, 30)
        print(f"[⚠️ FloodWait تست] {wait}s")
        await asyncio.sleep(wait)
        try:
            await client.send_message(new_chat.id, test_msg)
            print(f"[عضویت] ✅ «{title[:30]}» (بعد از FloodWait)")
            return "joined"
        except Exception as e2:
            if is_closed_error(e2):
                print(f"[عضویت] 🔒 «{title[:30]}» بسته → لف")
                await leave_entity(new_chat)
                return "closed"
            return "joined"

    except RPCError as e:
        if is_closed_error(e):
            print(f"[عضویت] 🔒 «{title[:30]}» بسته → لف فوری")
            ok = await leave_entity(new_chat)
            print(f"[عضویت] {'✅ لف شد' if ok else '❌ لف ناموفق'}")
            return "closed"
        print(f"[عضویت] ⚠️ «{title[:30]}»: {e}")
        return "joined"

    except Exception as e:
        if is_closed_error(e):
            print(f"[عضویت] 🔒 «{title[:30]}» بسته → لف")
            await leave_entity(new_chat)
            return "closed"
        print(f"[عضویت] ⚠️ «{title[:30]}»: {e}")
        return "joined"


# ============================================================
# اسکن و عضویت
# ============================================================
async def scan_and_join():
    attempted = set()
    cycle = 0
    while True:
        cycle += 1
        start = asyncio.get_event_loop().time()

        if not await is_active_hour():
            now = tehran_now().strftime("%H:%M")
            print(f"[اسکن] ⏰ {now} خارج از بازه. صبر ۳۰ دقیقه...")
            await asyncio.sleep(1800)
            continue

        joined = 0
        print(f"\n{'═' * 55}")
        print(f"[اسکن #{cycle}] هدف: {GROUPS_PER_SCAN} گروه")
        print(f"{'═' * 55}")

        for link in SOURCE_LINKS:
            if joined >= GROUPS_PER_SCAN:
                break
            entity = await resolve_source(link)
            if not entity:
                continue
            try:
                async for msg in client.iter_messages(entity, limit=100):
                    if joined >= GROUPS_PER_SCAN:
                        break
                    if not msg.raw_text:
                        continue
                    for found in re.findall(r"https?://\S+", msg.raw_text):
                        if joined >= GROUPS_PER_SCAN:
                            break
                        if "splus.ir" not in found and "t.me" not in found:
                            continue
                        h = extract_invite_hash(found)
                        if not h or h in attempted:
                            continue
                        attempted.add(h)
                        result = await join_and_verify(h)
                        if result == "joined":
                            joined += 1
                            print(f"[اسکن] ✅ ({joined}/{GROUPS_PER_SCAN})")
                        elif result == "closed":
                            print(f"[اسکن] 🔒 بسته — حساب نشد")
                        elif result == "channel":
                            print(f"[اسکن] ⏭ کانال")
                        elif result == "already":
                            print(f"[اسکن] ⏭ تکراری")
                        await asyncio.sleep(random.uniform(2, 5))
            except Exception as e:
                print(f"[اسکن] خطا در «{link}»: {e}")

        print(f"[اسکن #{cycle}] ✅ این دور {joined} گروه جدید")

        elapsed = asyncio.get_event_loop().time() - start
        remaining = SCAN_INTERVAL - elapsed
        if remaining > 0:
            print(f"[اسکن] ⏳ {int(remaining)} ثانیه تا دور بعدی...")
            await asyncio.sleep(remaining)


# ============================================================
# ارسال به گروه‌ها
# ============================================================
async def send_to_all_groups():
    cycle = 0
    while True:
        if not await is_active_hour():
            now = tehran_now().strftime("%H:%M")
            print(f"[ارسال] ⏰ {now} خارج از بازه. صبر ۳۰ دقیقه...")
            await asyncio.sleep(1800)
            continue

        cycle += 1
        try:
            dialogs = [d async for d in client.iter_groups()]
            random.shuffle(dialogs)
            sent = failed = left = 0
            print(f"\n[ارسال #{cycle}] {len(dialogs)} گروه در لیست")

            for dialog in dialogs:
                if not await is_active_hour():
                    break
                title = getattr(dialog, "title", "?")
                text = pick_message()

                try:
                    await client.send_message(dialog.id, text)
                    print(f"[ارسال] ✅ «{title[:30]}»")
                    sent += 1

                except FloodWaitError as e:
                    wait = e.seconds + random.randint(10, 30)
                    print(f"[⚠️ FloodWait ارسال] {wait}s")
                    await asyncio.sleep(wait)
                    try:
                        await client.send_message(dialog.id, pick_message())
                        print(f"[ارسال] ✅ «{title[:30]}»")
                        sent += 1
                    except Exception as e2:
                        print(f"[ارسال] ❌ «{title[:30]}»: {e2}")
                        failed += 1

                except RPCError as e:
                    if is_closed_error(e):
                        print(f"[ارسال] 🔒 «{title[:30]}» بسته → لف")
                        entity = getattr(dialog, "entity", None)
                        if entity is None:
                            try:
                                entity = await client.get_entity(dialog.id)
                            except Exception:
                                entity = None
                        ok = await leave_entity(entity)
                        print(f"[ارسال] {'✅ لف شد' if ok else '❌ لف ناموفق'}")
                        left += 1
                        failed += 1
                    else:
                        print(f"[ارسال] ❌ «{title[:30]}»: {e}")
                        failed += 1

                except Exception as e:
                    if is_closed_error(e):
                        print(f"[ارسال] 🔒 «{title[:30]}» بسته → لف")
                        entity = getattr(dialog, "entity", None)
                        if entity is None:
                            try:
                                entity = await client.get_entity(dialog.id)
                            except Exception:
                                entity = None
                        ok = await leave_entity(entity)
                        print(f"[ارسال] {'✅ لف شد' if ok else '❌ لف ناموفق'}")
                        left += 1
                        failed += 1
                    else:
                        print(f"[ارسال] ❌ «{title[:30]}»: {e}")
                        failed += 1

                await asyncio.sleep(random.uniform(1, 3))

            print(f"[ارسال #{cycle}] ✅ {sent} موفق | {failed} ناموفق | {left} لف")

        except Exception as e:
            print(f"[ارسال] خطای کلی: {e}")

        delay = random.uniform(SEND_MIN, SEND_MAX)
        print(f"... ارسال بعدی {int(delay // 60)}:{int(delay % 60):02d} دیگر")
        await asyncio.sleep(delay)


# ============================================================
# main
# ============================================================
async def main():
    print("═" * 60)
    print("🚀 ربات تبلیغگر سروش")
    print(f"⏰ {ACTIVE_START_HOUR}:00 تا {ACTIVE_END_HOUR}:00 (UTC+3:30)")
    print(f"📊 {GROUPS_PER_SCAN} گروه هر {SCAN_INTERVAL // 60} دقیقه")
    print(f"📨 هر {SEND_MIN // 60} تا {SEND_MAX // 60} دقیقه")
    print(f"💬 تعداد پیام‌ها: {len(AD_MESSAGES)}")
    for i, m in enumerate(AD_MESSAGES, 1):
        print(f"   {i}. {m}")
    print("═" * 60)

    await client.start()
    me = await client.get_me()
    print(f"✅ اکانت: {me.first_name} (id={me.id})\n")

    await asyncio.gather(
        scan_and_join(),
        send_to_all_groups(),
        client.run_until_disconnected(),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n⛔ متوقف شد.")
    except Exception as e:
        print(f"\n💥 خطای کلی: {e}")
        import traceback
        traceback.print_exc()

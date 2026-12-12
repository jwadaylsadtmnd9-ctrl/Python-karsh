import asyncio
import random
import re
from soroushthon import SoroushClient
from soroushthon.sessions import StringSession
from soroushthon.tl.functions.messages import (
    ImportChatInviteRequest,
    CheckChatInviteRequest,
    DeleteChatUserRequest,
)
from soroushthon.tl.functions.channels import LeaveChannelRequest
from soroushthon.tl.types import ChatInviteAlready, ChatInvite, Chat, Channel
from soroushthon.errors import FloodWaitError

# ============================================================
# 🔑 تنظیمات سشن
# ============================================================
SESSION_FILE_NAME = "naxo_bot_session"
SESSION_STRING = "1AwASaW0tc2VydmVyLnNwbHVzLmlyAbs-6bOK4BnrwsZQeSfRqi4v5zUN8r5DGgJDDuex96md5oHY_aN1aO270J55Keg5L3VAQmUPmeDr215MoO9IvNoP6NF9YOSiJFgT5n0zxHfS20G76nF5gUKfo-fJUzHMp8IIGMiEAMT00AZr1b9oiIVXwqYJ7hqUaCV5B3Pv1Vdk6SbCptNOLTpic9EXC5d4f7pCeVS8xZLWHsDUxyDBpv_n9DTFqfxgyqRFQ_qtH0GPl4raYmVoAfJO27bGusryeSO-j6BSB6gHSCgVW-Ezp3WVkY9b32p6HqhUfpZOYRTNE3FWg1WJAh5pbxW6oIhflY-yMv1moTERrQe9iedCO8J9"

# ============================================================
# 🔗 کانال‌های منبع
# ============================================================
SOURCE_LINKS = [
    "https://splus.ir/Linkv29",
    "https://splus.ir/link_d",
    "https://splus.ir/Parsyan_marbi200",
    "https://splus.ir/Jahaneyan",
]

# ============================================================
# 💬 پیام گروه
# ============================================================
GROUP_MESSAGE = "بیـ.و رو ببین برات چی گزاشتمم🥵🥵"

# ============================================================
# ⚡ تنظیمات
# ============================================================
SCAN_DELAY = (50, 150)        # ۱۰ تا ۲۰ دقیقه بین اسکن
GROUPS_PER_SCAN = 7             # ۴ گروه در هر اسکن
SEND_DELAY = (10, 15)           # ۱۵ تا ۴۵ ثانیه بین پیام‌ها
LEAVE_DELAY = (5, 15)           # ۵ تا ۱۵ ثانیه بین ترک‌ها
LONG_REST = (30, 40)          # ۵ تا ۱۵ دقیقه استراحت بین دورها
MAX_MESSAGES_PER_CYCLE = 10     # حداکثر پیام در هر دور
JOIN_ATTEMPT_DELAY = (2, 6)     # بین تلاش‌های عضویت
# ============================================================

source_entities: list = []


def build_client():
    if SESSION_STRING and SESSION_STRING != "PASTE_YOUR_SESSION_STRING_HERE":
        print("[کلاینت] SESSION_STRING")
        return SoroushClient(StringSession(SESSION_STRING))
    if SESSION_FILE_NAME:
        print(f"[کلاینت] فایل سشن «{SESSION_FILE_NAME}»")
        return SoroushClient.for_account(SESSION_FILE_NAME)
    raise ValueError("سشن تنظیم نشده!")


client = build_client()


async def human_delay(min_sec=1, max_sec=5):
    await asyncio.sleep(random.uniform(min_sec, max_sec))


# ---------------------------------------------------------
# استخراج هش از لینک
# ---------------------------------------------------------
def extract_invite_hash(link: str):
    part = re.sub(r"^https?://[^/]+/", "", link.strip()).split("?")[0]
    for prefix in ("joingroup/", "joinchat/", "+"):
        if prefix in part:
            return part.split(prefix)[-1] or None
    return part or None


# ---------------------------------------------------------
# باز کردن کانال منبع
# ---------------------------------------------------------
async def resolve_source(link: str):
    key = extract_invite_hash(link)
    if not key:
        print(f"[منبع] لینک نامعتبر: {link}")
        return None
    try:
        info = await client(CheckChatInviteRequest(key))
        if isinstance(info, ChatInviteAlready):
            print(f"[منبع] «{link}» ← از قبل عضو")
            return info.chat
        elif isinstance(info, ChatInvite):
            result = await client(ImportChatInviteRequest(key))
            if result.chats:
                print(f"[منبع] «{link}» ← عضو شدیم")
                return result.chats[0]
    except FloodWaitError as e:
        wait = e.seconds + 10
        print(f"[⚠️ FloodWait منبع] {wait}s")
        await asyncio.sleep(wait)
        return None
    except Exception as e:
        print(f"[منبع] خطا «{link}»: {e}")
    try:
        return await client.get_entity(key)
    except Exception:
        return None


async def join_source_channels():
    for link in SOURCE_LINKS:
        entity = await resolve_source(link)
        if entity:
            source_entities.append(entity)
    if not source_entities:
        print("[منبع] ❌ هیچ کانالی باز نشد!")
    else:
        print(f"[منبع] ✅ {len(source_entities)} کانال باز شد.")


# ---------------------------------------------------------
# عضویت در گروه
# ---------------------------------------------------------
async def try_join_group(invite_hash: str) -> str:
    try:
        info = await client(CheckChatInviteRequest(invite_hash))
        if isinstance(info, ChatInviteAlready):
            return "already"
        if isinstance(info, ChatInvite):
            if getattr(info, "broadcast", False):
                return "channel"
            await client(ImportChatInviteRequest(invite_hash))
            print(f"[عضویت] ✅ «{getattr(info, 'title', invite_hash)}»")
            return "joined"
    except FloodWaitError as e:
        wait = e.seconds + random.randint(5, 20)
        print(f"[⚠️ FloodWait عضویت] {wait}s")
        await asyncio.sleep(wait)
        return "flood_wait"
    except Exception as e:
        print(f"[عضویت] ❌ «{invite_hash[:20]}»: {e}")
    return "error"


# ---------------------------------------------------------
# ترک گروه
# ---------------------------------------------------------
async def leave_group(dialog) -> bool:
    entity = getattr(dialog, "entity", None)
    if entity is None:
        try:
            entity = await client.get_entity(dialog.id)
        except Exception:
            return False
    try:
        await client.delete_dialog(entity)
        return True
    except Exception:
        pass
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
    return False


# ---------------------------------------------------------
# اسکن کانال‌ها و عضویت
# ---------------------------------------------------------
async def scan_and_join():
    attempted = set()
    while True:
        joined = 0
        try:
            for entity in list(source_entities):
                if joined >= GROUPS_PER_SCAN:
                    break
                try:
                    async for msg in client.iter_messages(entity, limit=50):
                        if joined >= GROUPS_PER_SCAN:
                            break
                        if not msg.raw_text:
                            continue
                        for link in re.findall(r"https?://\S+", msg.raw_text):
                            if joined >= GROUPS_PER_SCAN:
                                break
                            if "splus.ir" not in link and "t.me" not in link:
                                continue
                            h = extract_invite_hash(link)
                            if not h or h in attempted:
                                continue
                            attempted.add(h)
                            result = await try_join_group(h)
                            if result == "joined":
                                joined += 1
                                print(f"[اسکن] پیشرفت: {joined}/{GROUPS_PER_SCAN}")
                            await human_delay(*JOIN_ATTEMPT_DELAY)
                except FloodWaitError as e:
                    print(f"[⚠️ FloodWait اسکن] {e.seconds}s")
                    await asyncio.sleep(e.seconds + 10)
                except Exception as e:
                    print(f"[اسکن] خطا: {e}")
        except Exception as e:
            print(f"[اسکن] خطای کلی: {e}")

        print(f"[اسکن] این دور {joined} گروه جدید.")
        delay = random.randint(*SCAN_DELAY)
        print(f"... اسکن بعدی تا {delay // 60} دقیقه دیگر ...")
        await asyncio.sleep(delay)


# ---------------------------------------------------------
# ارسال پیام به گروه‌ها
# ---------------------------------------------------------
async def broadcaster():
    while True:
        try:
            dialogs = [d async for d in client.iter_groups()]
            if not dialogs:
                print("[گروه] هیچ گروهی نیست.")
            else:
                random.shuffle(dialogs)
                limit = min(len(dialogs), MAX_MESSAGES_PER_CYCLE)
                sent = 0
                for dialog in dialogs[:limit]:
                    title = getattr(dialog, "title", "?")
                    try:
                        await client.set_typing(dialog.id, typing=True)
                        await human_delay(1, 2)
                        await client.set_typing(dialog.id, typing=False)
                        await client.send_message(dialog.id, GROUP_MESSAGE)
                        print(f"[گروه] ✅ «{title}»")
                        sent += 1
                    except FloodWaitError as e:
                        wait = e.seconds + 10
                        print(f"[⚠️ FloodWait] {wait}s")
                        await asyncio.sleep(wait)
                    except Exception as e:
                        print(f"[گروه] ❌ «{title}»: {e} → ترک...")
                        ok = await leave_group(dialog)
                        print(f"[گروه] ترک: {'✅' if ok else '❌'}")
                    await human_delay(*SEND_DELAY)
                print(f"[گروه] این دور {sent} پیام.")
        except Exception as e:
            print(f"[گروه] خطای کلی: {e}")

        rest = random.randint(*LONG_REST)
        print(f"... استراحت تا {rest // 60}:{rest % 60:02d} ...")
        await asyncio.sleep(rest)


# ---------------------------------------------------------
# اجرا
# ---------------------------------------------------------
async def main():
    print("═" * 50)
    print("🚀 ربات راه‌اندازی")
    print("═" * 50)
    await client.start()
    me = await client.get_me()
    print(f"✅ اکانت: {me.first_name} (id={me.id})")
    print(f"🔗 کانال منبع: {len(SOURCE_LINKS)}")
    print(f"📊 گروه در هر اسکن: {GROUPS_PER_SCAN}")
    print(f"💬 پیام: {GROUP_MESSAGE}")
    print("═" * 50)

    await join_source_channels()
    if not source_entities:
        print("\n❌ هیچ کانال منبعی باز نشد!")
        return

    print(f"\n✅ شروع با {len(source_entities)} کانال\n")

    await asyncio.gather(
        scan_and_join(),
        broadcaster(),
        client.run_until_disconnected(),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n⛔ متوقف شد.")
    except Exception as e:
        print(f"\n💥 خطا: {e}")
        import traceback
        traceback.print_exc()

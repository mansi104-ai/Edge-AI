"""Send a message to your phone through a Telegram bot.

Create a file named .env next to this script:
    TELEGRAM_TOKEN=token from @BotFather
    TELEGRAM_CHAT_ID=your chat number

Find your chat number:  python notify.py chatid
Send a test message:    python notify.py "Hello from my room door"
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ENV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")


def setting(name):
    if os.path.exists(ENV_FILE):
        # utf-8-sig copes with the marker some Windows editors add
        with open(ENV_FILE, encoding="utf-8-sig") as env:
            for line in env:
                key, _, value = line.partition("=")
                if key.strip() == name:
                    return value.strip().strip("\"'")
    sys.exit(f"Add {name}=... to {ENV_FILE}")


def telegram(method, **params):
    url = f"https://api.telegram.org/bot{setting('TELEGRAM_TOKEN')}/{method}"
    data = urllib.parse.urlencode(params).encode()
    try:
        with urllib.request.urlopen(url, data, timeout=30) as response:
            return json.load(response)["result"]
    except urllib.error.HTTPError as error:
        sys.exit(f"Telegram refused: {error.code}. Check the token and chat number.")
    except urllib.error.URLError as error:
        sys.exit(f"Could not reach Telegram: {error.reason}")


def send(text):
    telegram("sendMessage", chat_id=setting("TELEGRAM_CHAT_ID"), text=text)


def send_photo(path, caption):
    import requests  # already installed along with ultralytics

    url = f"https://api.telegram.org/bot{setting('TELEGRAM_TOKEN')}/sendPhoto"
    try:
        with open(path, "rb") as photo:
            response = requests.post(
                url, data={"chat_id": setting("TELEGRAM_CHAT_ID"), "caption": caption},
                files={"photo": photo}, timeout=30)
    except requests.RequestException as error:
        # the error text contains the token, so print only its type
        sys.exit(f"Could not send the photo: {type(error).__name__}")
    if not response.ok:
        sys.exit(f"Telegram refused the photo: {response.status_code}")


def watch_replies(handle):
    """Call handle(text) for each new message you send to the bot. Runs forever."""
    offset = None
    while True:
        try:
            if offset is None:  # skip messages sent before the program started
                old = telegram("getUpdates", offset=-1)
                offset = old[-1]["update_id"] + 1 if old else 0
            for update in telegram("getUpdates", offset=offset, timeout=20):
                offset = update["update_id"] + 1
                message = update.get("message", {})
                text = message.get("text", "")
                mine = str(message.get("chat", {}).get("id")) == setting("TELEGRAM_CHAT_ID")
                if mine and text and not text.startswith("/"):
                    handle(text)
        except (Exception, SystemExit) as error:
            print("Waiting for replies failed:", type(error).__name__)
            time.sleep(5)


def show_chat_id():
    chats = {u["message"]["chat"]["id"]: u["message"]["chat"].get("first_name", "")
             for u in telegram("getUpdates") if "message" in u}
    if not chats:
        sys.exit("No messages yet. Send 'hi' to your bot in Telegram, then retry.")
    for chat_id, name in chats.items():
        print(f"TELEGRAM_CHAT_ID={chat_id}   ({name})")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if sys.argv[1] == "chatid":
        show_chat_id()
    else:
        send(" ".join(sys.argv[1:]))
        print("Sent")
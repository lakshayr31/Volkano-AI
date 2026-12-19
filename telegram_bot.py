"""Private Telegram chats for the local Fieldwork server."""

import hmac
import json
import os
import time
import urllib.error
import urllib.request


class Bot:
    def __init__(self, path, turn, select):
        token = os.getenv("TELEGRAM_BOT_TOKEN")
        if not token and path.is_file():
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                if line.startswith("TELEGRAM_BOT_TOKEN="):
                    token = line.partition("=")[2].strip()
        if not token:
            raise SystemExit("Set TELEGRAM_BOT_TOKEN or fill in telegram-demo/.env.")
        self.token = token
        self.turn = turn
        self.select = select
        self.pending = {}

    def call(self, method, **fields):
        request = urllib.request.Request(
            f"https://api.telegram.org/bot{self.token}/{method}",
            json.dumps(fields).encode(), {"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=40) as response:
            return json.load(response)["result"]

    def check(self):
        try:
            if self.call("getMe")["username"].lower() != "volcanointerviewbot":
                raise SystemExit("Expected @volcanointerviewbot. Check the configured token.")
            if self.call("getWebhookInfo")["url"]:
                raise SystemExit("A webhook is already configured. Polling cannot start.")
        except Exception:
            raise SystemExit("Telegram verification failed. Check token and network.") from None

    def message(self, key, uid, text):
        if not text:
            return "Please send text only."
        if text == "/start" or text.startswith("/start "):
            self.pending.pop(key, None)
            sid, title = self.select(text[6:].strip())
            self.pending[key] = sid
            return (
                "Hi! We’re Volkano-AI, a research company. "
                f"We’d love to hear about your experience in our short study, “{title}”.\n\n"
                "We save and use your answers only for research and to develop insights. "
                "An external AI service may process excerpts to ask follow-up questions and "
                "help us analyze responses. We don’t ask for customer details. Please leave "
                "out names, contact information and other personal details.\n\n"
                "Taking part is optional. Reply Yes to begin or No to decline.\n"
                "Send /stop during the interview to exclude your answers from findings. "
                "Earlier replies will stay saved."
            )
        data = dict(channel="telegram", session_id=key, update_id=uid)
        if key in self.pending and text.casefold() in ("no", "no thanks"):
            self.pending.pop(key)
            return "Thanks. No new interview was started."
        if text == "/stop":
            data.update(action="stop")
        elif text.casefold() in ("/agree", "yes", "i agree") and key in self.pending:
            data.update(action="begin", invite_code=self.pending[key], consent=True, ai_consent=True)
        elif key in self.pending:
            return "Reply Yes to participate or No to decline."
        elif text in ("/skip", "/resume", "/agree"):
            data.update(action="skip" if text == "/skip" else "resume")
        elif text.startswith("/"):
            return "Use /start, /resume, /skip or /stop."
        else:
            data.update(response=text)
        result = self.turn(data)
        self.pending.pop(key, None)
        if result["stopped"]:
            return "Interview stopped. Previous answers remain saved but are excluded from findings."
        if result["interview_complete"]:
            return "Thank you! Your interview is complete."
        return result["next_question"] + ("\n\nOptional · /skip" if result["can_skip"] else "")

    def handle(self, update):
        message = update.get("message", {})
        chat = message.get("chat", {})
        if chat.get("type") != "private":
            return
        key = hmac.digest(self.token.encode(), str(chat["id"]).encode(), "sha256").hex()
        try:
            reply = self.message(key, update["update_id"], message.get("text", "").strip())
        except ValueError as exc:
            reply = str(exc)
        self.call("sendMessage", chat_id=chat["id"], text=reply[:4096])

    def poll(self):
        offset = None
        while True:
            try:
                for update in self.call("getUpdates", offset=offset, timeout=25, allowed_updates=["message"]):
                    try:
                        self.handle(update)
                    except urllib.error.HTTPError as exc:
                        if exc.code not in (400, 403):
                            raise
                        print("Telegram chat unavailable. Skipping undeliverable reply.", flush=True)
                    offset = update["update_id"] + 1
            except Exception as exc:
                # HTTP exception details may include the bot token.
                print("Telegram polling error:", type(exc).__name__, "Retrying in 5s.", flush=True)
                time.sleep(5)

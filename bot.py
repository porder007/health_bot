"""Запуск Telegram и приём запросов с iPhone на одном ПК."""

import json
import os
import re
import secrets
import subprocess
import time
from datetime import date
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
from threading import Lock, Thread

from telebot.types import ReplyKeyboardMarkup
import uvicorn
from fastapi import FastAPI, Header, HTTPException

import health
import storage
from setup_bot import setup

app = FastAPI(openapi_url=None)
lock = Lock()
codes = {}
MENU = Path(__file__).with_name("buttons.json")
BUTTONS = json.loads(MENU.read_text(encoding="utf-8"))
HELP = Path(__file__).with_name("help.txt").read_text(encoding="utf-8")


@app.post("/api/health/sync")
def sync(payload: dict, x_sync_code: str = Header(default="")):
    """Проверяет одноразовый код и сохраняет измерения.
    :param payload: Дата и показатели из «Команд».
    :param x_sync_code: Значение заголовка X-Sync-Code.
    :return: Подтверждение записи для iPhone."""
    with lock:
        uid = None
        for user, (code, expires) in codes.items():
            if code == x_sync_code and time.time() < expires:
                uid = user
                break
        if uid is None:
            raise HTTPException(401, "Получите новый /sync")
        payload = {key.strip(): value for key, value in payload.items()}
        day = str(payload.pop("date", "")).strip()
        try:
            health.check_date(day)
        except ValueError:
            raise HTTPException(422, "date — нужна дата ГГГГ-ММ-ДД до завтра.")
        steps = payload.get("steps")
        if isinstance(steps, str):
            text = steps.strip().replace(",", ".")
            digits = re.sub(r"\.0+$", "", text)
            if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:\s[0-9]{3})+", digits):
                raise HTTPException(422, "steps — укажи число без единиц.")
            digits = "".join(digits.split())
            if len(digits) > 10:
                raise HTTPException(422, "steps — слишком много цифр.")
            payload["steps"] = int(digits)
        try:
            data = storage.load(uid)
            try:
                answer = health.record(data, day, payload)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
            storage.save(uid, data)
        except (ValueError, TypeError, KeyError, OSError):
            raise HTTPException(503, "Ошибка хранения данных.")
        del codes[uid]
        return {"result": answer}


def answer(uid, text, photo=""):
    """Разбирает команду в личном чате.
    :param uid: Идентификатор отправителя.
    :param text: Сообщение или подпись к фотографии.
    :param photo: Идентификатор фотографии Telegram.
    :return: Список пар из текста и идентификатора фото."""
    text = BUTTONS.get(text, text)
    parts = text.replace(":", " ").split()
    cmd = parts[0].lower() if parts else "/help"
    args = parts[1:]
    if cmd == "/sync":
        code = secrets.token_urlsafe(18)
        codes[uid] = (code, time.time() + 600)
        return [(code, "")]
    if cmd == "/delete" and args == ["YES"]:
        storage.save(uid, None)
        codes.pop(uid, None)
        return [("Профиль удалён.", "")]
    data = storage.load(uid)
    if cmd == "/name" and args:
        data["name"] = " ".join(args)[:60]
        result = "Имя сохранено."
    elif cmd == "/stats":
        return [(health.report(data, args), "")]
    elif cmd == "/history":
        return [(health.report(data, args or ["7"], history=True), "")]
    elif cmd == "/products":
        return [("🍎 /food яблоко 150\n" + "\n".join(storage.FOODS), "")]
    elif cmd in ("/goal", "/goals"):
        result = health.goals(data, args)
    elif cmd == "/food":
        if len(text) > 900:
            raise ValueError("Сократите описание.")
        result = storage.food(data, args, photo)
    elif cmd == "/diary":
        day = args[0] if args else date.today().isoformat()
        health.check_date(day)
        return storage.diary(data, day)
    elif cmd in ("шаги", "дистанция", "энергия") and len(args) == 1:
        keys = {"шаги": "steps", "дистанция": "distance", "энергия": "energy"}
        values = {keys[cmd]: float(args[0].replace(",", "."))}
        result = health.record(data, date.today().isoformat(), values)
    else:
        return [("Привет, " + (data["name"] or "гость") + "!\n" + HELP, "")]
    storage.save(uid, data)
    return [(result, "")]


def find_host():
    """Выбирает локальный адрес Windows для приёма данных с iPhone.

    :return: Адрес из BOT_HOST, адрес сети или 127.0.0.1 для работы без LAN.
    """
    override = os.getenv("BOT_HOST", "").strip()
    if override:
        print("Используется BOT_HOST:", override)
        return override
    if os.name != "nt":
        return "127.0.0.1"
    command = """
    $ErrorActionPreference = 'Stop'
    $cards = Get-NetAdapter -Physical | Where-Object Status -eq 'Up'
    foreach ($card in $cards) {
        $net = Get-NetIPConfiguration -InterfaceIndex $card.ifIndex `
            -ErrorAction SilentlyContinue
        $rank = if ($net.IPv4DefaultGateway) { 0 } else { 2 }
        if ($card.ifType -ne 71) { $rank += 1 }
        foreach ($ip in $net.IPv4Address) {
            if ($ip.AddressState -eq 'Preferred' -and -not $ip.SkipAsSource) {
                "$rank $($ip.IPAddress)"
            }
        }
    }
    """
    powershell = (Path(os.environ.get("SystemRoot", "C:/Windows"))
                  / "System32/WindowsPowerShell/v1.0/powershell.exe")
    try:
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive",
             "-Command", command],
            capture_output=True, check=True, timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        print("Не удалось получить список сетей Windows.")
        return "127.0.0.1"
    networks = [IPv4Network(block) for block in
                ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")]
    candidates = []
    for line in result.stdout.decode("ascii", errors="ignore").splitlines():
        try:
            rank, address = line.split()
            ip = IPv4Address(address)
            if any(ip in network for network in networks):
                candidates.append((int(rank), address))
        except ValueError:
            continue
    return min(candidates)[1] if candidates else "127.0.0.1"


def main():
    """Запускает бота в отдельном потоке и API на локальном порту."""
    try:
        bot = setup()
    except (EOFError, KeyboardInterrupt):
        print("\nНастройка отменена.")
        return
    menu = ReplyKeyboardMarkup(resize_keyboard=True, row_width=3)
    menu.add(*BUTTONS)

    @bot.message_handler(content_types=["text", "photo"])
    def receive(message):
        """Отвечает в личном чате.
        :param message: Входящее сообщение Telegram."""
        if message.chat.type != "private":
            return
        uid = message.from_user.id
        text = message.text or message.caption or ""
        photo = message.photo[-1].file_id if message.photo else ""
        try:
            with lock:
                replies = answer(uid, text, photo)
        except (ValueError, TypeError):
            replies = [("Проверьте формат, дату и числа. /help", "")]
        except OSError:
            replies = [("Не удалось открыть хранилище.", "")]
        for line, image in replies:
            if image:
                bot.send_photo(uid, image, caption=line)
            else:
                bot.send_message(uid, line, reply_markup=menu)

    Thread(target=bot.infinity_polling, daemon=True).start()
    host = find_host()
    if host == "127.0.0.1":
        print("Только Telegram. Передача с iPhone недоступна.")
        print("Проверьте Wi-Fi и перезапустите бота или задайте BOT_HOST.")
    elif host == "0.0.0.0":
        print("Для iPhone используйте локальный IP вместо 0.0.0.0.")
    else:
        print(f"URL для iPhone: http://{host}:8000/api/health/sync")
    uvicorn.run(app, host=host, port=8000, access_log=False)


if __name__ == "__main__":
    main()

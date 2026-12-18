"""Подключение TeamFit к Telegram."""

import os
import re
import webbrowser
from getpass import getpass

import telebot
from requests.exceptions import RequestException
from telebot.apihelper import ApiException, ApiTelegramException


def setup():
    """Помогает создать или подключить бота.

    :return: Клиент Telegram с проверенным токеном.
    """
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        print("TeamFit — настройка Telegram")
        print("1. Создать нового бота\n2. Подключить своего бота\n0. Выйти")
        choice = input("Выберите пункт: ").strip()
        while choice not in ("0", "1", "2"):
            choice = input("Введите 1, 2 или 0: ").strip()
        if choice == "0":
            raise SystemExit
        if choice == "1":
            print("В https://t.me/BotFather отправьте /newbot.")
            print("Задайте название и свободное имя с окончанием bot.")
            try:
                webbrowser.open("https://t.me/BotFather")
            except (webbrowser.Error, OSError):
                print("Откройте ссылку вручную.")
        else:
            print("Где взять токен: @BotFather → /mybots → ваш бот → API Token")

    while True:
        value = token or input("Вставьте токен: ").strip()
        if re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", value):
            try:
                bot = telebot.TeleBot(value, threaded=False)
                user = bot.get_me()
                print(f"Ваш бот: https://t.me/{user.username}")
                return bot
            except ApiTelegramException as exc:
                if exc.error_code not in (401, 404):
                    raise SystemExit("Повторите запуск позже.") from None
            except (RequestException, ApiException, OSError):
                raise SystemExit("Проверьте доступ к Telegram.") from None
        if token:
            raise SystemExit("Проверьте переменную BOT_TOKEN.")
        print("Неверный токен. Скопируйте его целиком из @BotFather.")

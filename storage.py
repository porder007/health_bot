"""Профили пользователей и дневник питания."""

import json
import os
from datetime import date
from pathlib import Path

CATALOG = Path(__file__).with_name("foods.json")
FOODS = json.loads(CATALOG.read_text(encoding="utf-8"))
FOLDER = Path(os.getenv("DATA_DIR", "data"))


def load(uid):
    """Читает профиль без перезаписи повреждённых файлов.
    :param uid: Числовой ID Telegram.
    :return: Профиль или пустая структура при первом обращении."""
    path = FOLDER / f"{uid}.json"
    if not path.exists():
        return {"days": {}, "goals": {}, "food": [], "name": ""}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data["name"], str):
            raise OSError("Неверное имя")
        if not isinstance(data["days"], dict):
            raise OSError("Нет истории активности")
        for day, metrics in data["days"].items():
            date.fromisoformat(day)
            if not isinstance(metrics, dict):
                raise OSError("Неверный формат измерений")
            for number in metrics.values():
                if type(number) not in (int, float):
                    raise OSError("Ожидалось число")
                if not 0 <= number <= 10**9:
                    raise OSError("Некорректное измерение")
        if not isinstance(data["goals"], dict):
            raise OSError("Неверный формат целей")
        for key, target in data["goals"].items():
            if key not in ("steps", "distance", "energy"):
                raise OSError("Неизвестный тип цели")
            if type(target) not in (int, float) or not 0 < target <= 10**9:
                raise OSError("Некорректная цель")
        if not isinstance(data["food"], list):
            raise OSError("Неверный формат дневника")
        for item in data["food"]:
            date.fromisoformat(item["day"])
            if not all(isinstance(item[k], str) for k in ("text", "photo")):
                raise OSError("Ошибка в записи питания")
            values = item.get("values", [])
            if not isinstance(values, list) or len(values) not in (0, 4):
                raise OSError("Ошибка в составе блюда")
            for value in values:
                if type(value) not in (int, float) or not 0 <= value <= 10**9:
                    raise OSError("Ошибка в пищевой ценности")
        return data
    except (ValueError, KeyError, TypeError) as exc:
        raise OSError("Не удалось прочитать профиль") from exc


def save(uid, data):
    """Заменяет файл после успешной записи.
    :param uid: Числовой ID Telegram.
    :param data: Профиль или None для удаления."""
    path = FOLDER / f"{uid}.json"
    if data is None:
        path.unlink(missing_ok=True)
        return
    FOLDER.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


def food(data, args, photo):
    """Добавляет приём пищи.
    :param data: Профиль пользователя.
    :param args: Название и необязательная масса в граммах.
    :param photo: Идентификатор фото в Telegram или пустая строка.
    :return: Описание записи."""
    if not args:
        raise ValueError("Пример /food яблоко 150")
    text = " ".join(args)
    nutrition = []
    try:
        grams = float(args[-1].replace(",", "."))
    except ValueError:
        grams = None
    if grams is not None:
        if not 0 < grams <= 100000 or len(args) == 1:
            raise ValueError("Проверьте название и массу.")
        name = " ".join(args[:-1])
        text = f"{name} {grams:g} г"
        key = name.lower().replace(",", ".")
        if key == "кефир":
            key = "кефир 2.5%"
        if key in FOODS:
            ratio = grams / 100
            nutrition = [value * ratio for value in FOODS[key]]
            kcal, protein, fat, carbs = nutrition
            text += f" (около {kcal:.0f} ккал)"
            text += f"\nБелки {protein:.1f} г"
            text += f" · Жиры {fat:.1f} г"
            text += f" · Углеводы {carbs:.1f} г"
    day = date.today().isoformat()
    entry = {"day": day, "text": text, "photo": photo, "values": nutrition}
    data["food"].append(entry)
    return "Добавлено — " + text


def diary(data, day):
    """Показывает блюда и суммирует только известные порции.
    :param data: Профиль пользователя.
    :param day: Дата в формате ГГГГ-ММ-ДД.
    :return: Пары из текста и идентификатора фото."""
    entries = []
    totals = [0, 0, 0, 0]
    counted = 0
    for item in data["food"]:
        if item["day"] != day:
            continue
        entries.append((item["text"], item["photo"]))
        values = item.get("values")
        if values:
            counted += 1
            for index in range(4):
                totals[index] += values[index]
    if not entries:
        return [("Нет записей.", "")]
    summary = f"{day} · Учтено порций {counted} из {len(entries)}"
    if counted:
        kcal, protein, fat, carbs = totals
        summary += f"\nОколо {kcal:.0f} ккал"
        summary += f"\nБ {protein:.1f} г · Ж {fat:.1f} г · У {carbs:.1f} г"
    else:
        summary += "\nДля расчёта укажи продукт из /products и массу."
    entries.append((summary, ""))
    return entries

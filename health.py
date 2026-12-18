"""Дневные показатели, отчёты и цели."""

from datetime import date, timedelta

LABELS = {"steps": "Шаги", "distance": "Км", "energy": "Ккал"}


def check_date(text):
    """Проверяет дату.
    :param text: Дата в формате ГГГГ-ММ-ДД.
    :return: Объект date для сравнения дат."""
    day = date.fromisoformat(text)
    if day > date.today() or text != day.isoformat():
        raise ValueError("Проверьте дату.")
    return day


def record(data, day, values):
    """Записывает переданные итоги дня.
    :param data: Профиль пользователя.
    :param day: Дата строкой.
    :param values: Словарь показателей и чисел.
    :return: Подтверждение записи."""
    check_date(day)
    if not values:
        raise ValueError("Нет показателей.")
    for key, number in values.items():
        if key not in LABELS or type(number) not in (int, float):
            raise ValueError("Проверьте тип показателя и число.")
        if not 0 <= number <= 10**9:
            raise ValueError("Недопустимое значение.")
        if key == "steps" and int(number) != number:
            raise ValueError("Шаги должны быть целыми.")
    daily = data["days"].setdefault(day, {})
    daily.update(values)
    return f"Сохранено за {day}."


def period(args):
    """Находит границы периода.
    :param args: Список с названием периода или двумя датами.
    :return: Первый и последний день включительно."""
    today = date.today()
    if args == ["вчера"]:
        yesterday = today - timedelta(days=1)
        return yesterday, yesterday
    starts = {
        "день": today,
        "7": today - timedelta(days=6),
        "неделя": today - timedelta(days=today.weekday()),
        "месяц": today.replace(day=1),
        "год": today.replace(month=1, day=1),
    }
    if len(args) == 2:
        start = check_date(args[0])
        end = check_date(args[1])
        if start > end:
            raise ValueError("Начало позже конца.")
        return start, end
    if not args:
        return starts["неделя"], today
    if len(args) != 1 or args[0] not in starts:
        raise ValueError("Периоды — день, вчера, 7, неделя, месяц, год.")
    return starts[args[0]], today


def report(data, args, history=False):
    """Считает суммы и средние по дням с измерениями.
    :param data: Профиль пользователя.
    :param args: Параметры периода из команды.
    :param history: Показать дни отдельно.
    :return: Текст отчёта."""
    start, end = period(args)
    days = []
    for day in sorted(data["days"], reverse=True):
        if start <= date.fromisoformat(day) <= end:
            days.append(day)
    if not days:
        return "Нет данных за период."
    if history:
        lines = ["📅 История активности"]
        for day in days[:31]:
            parts = []
            for key, label in LABELS.items():
                if key in data["days"][day]:
                    value = data["days"][day][key]
                    number = f"{value:.2f}"
                    if key == "steps":
                        number = str(int(value))
                    parts.append(f"{label} {number}")
            lines.append(day + "  ·  " + " / ".join(parts))
        if len(days) > 31:
            lines.append("Показан 31 день. Уточните даты в /history.")
        return "\n".join(lines)
    rows = [data["days"][day] for day in days]
    lines = [f"📊 {start}" if start == end else f"📊 {start} — {end}"]
    for key, label in LABELS.items():
        numbers = [row[key] for row in rows if key in row]
        if not numbers:
            continue
        total = sum(numbers)
        amount = f"{total:.0f}" if key == "steps" else f"{total:.2f}"
        target = data["goals"].get(key)
        if start == end:
            lines.append(f"{label} — {amount}")
            if target:
                lines.append(f"Цель {label} — {total / target:.0%}")
            continue
        average = total / len(numbers)
        lines.append(f"{label} всего {amount}, среднее {average:.2f}")
        if target:
            count = sum(n >= target for n in numbers)
            lines.append(f"Цель {label} — {count} из {len(numbers)}")
    return "\n".join(lines)


def goals(data, args):
    """Изменяет цели и показывает прогресс за сегодня.
    :param data: Профиль пользователя.
    :param args: Тип и цель, ноль удаляет цель.
    :return: Список целей с процентами."""
    targets = data["goals"]
    if args:
        if len(args) != 2 or args[0] not in LABELS:
            raise ValueError("Пример /goal steps 8000")
        key = args[0]
        target = float(args[1].replace(",", "."))
        if key == "steps" and not target.is_integer():
            raise ValueError("Шаги должны быть целыми.")
        if target != 0 and not 0.001 <= target <= 10**9:
            raise ValueError("Проверьте цель.")
        if target == 0:
            targets.pop(key, None)
        else:
            targets[key] = target
    today = data["days"].get(date.today().isoformat(), {})
    lines = []
    for key, target in targets.items():
        progress = "нет данных"
        if key in today:
            progress = f"{today[key] / target:.0%}"
        lines.append(f"{LABELS[key]} — цель {target:g}, {progress}")
    return "\n".join(lines) or "Цели не заданы."

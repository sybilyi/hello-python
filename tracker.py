#!/usr/bin/env python3
"""Трекер учёбы и жизни.

Одна команда в день утром, одна вечером. Больше ничего не нужно.

    python3 tracker.py init          # создать стартовый набор привычек
    python3 tracker.py today         # утренний экран: что делать сегодня
    python3 tracker.py done <id>     # отметить привычку
    python3 tracker.py task "текст"  # добавить задачу
    python3 tracker.py study Python 45
    python3 tracker.py note "как прошёл день"
    python3 tracker.py week          # воскресный обзор

Данные лежат в ~/.life-tracker/data.json (путь можно переопределить
переменной окружения LIFE_TRACKER_DATA). Никаких зависимостей, только stdlib.
"""

import argparse
import json
import os
import sys
from datetime import date, timedelta

DATA_PATH = os.environ.get(
    "LIFE_TRACKER_DATA",
    os.path.join(os.path.expanduser("~"), ".life-tracker", "data.json"),
)

EMPTY = {"habits": [], "habit_log": {}, "tasks": [], "study": [], "notes": {}}

WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]

STARTER_HABITS = [
    "Учёба 30 минут",
    "Спорт / прогулка",
    "Сон до 00:30",
    "Отметиться в трекере",
]


# --- хранилище ---------------------------------------------------------------


def load():
    if not os.path.exists(DATA_PATH):
        return json.loads(json.dumps(EMPTY))
    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)
    for key, default in EMPTY.items():
        data.setdefault(key, json.loads(json.dumps(default)))
    return data


def save(data):
    os.makedirs(os.path.dirname(DATA_PATH) or ".", exist_ok=True)
    tmp = DATA_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DATA_PATH)


def next_id(items):
    return max((item["id"] for item in items), default=0) + 1


def today_str():
    return date.today().isoformat()


def parse_day(value):
    """Принимает YYYY-MM-DD, 'today', 'yesterday' или смещение вида -2."""
    if value in (None, "", "today"):
        return date.today()
    if value == "yesterday":
        return date.today() - timedelta(days=1)
    try:
        return date.today() + timedelta(days=int(value))
    except ValueError:
        pass
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise SystemExit(f"Не понял дату: {value!r}. Формат: YYYY-MM-DD, today, yesterday или -2")


# --- вычисления --------------------------------------------------------------


def active_habits(data):
    return [h for h in data["habits"] if not h.get("archived")]


def done_on(data, day):
    return set(data["habit_log"].get(day.isoformat(), []))


def streak(data, habit_id, day=None):
    """Сколько дней подряд привычка отмечена, считая от сегодня назад.

    Сегодняшний неотмеченный день серию не рвёт — день ещё не кончился.
    """
    day = day or date.today()
    count = 0
    cursor = day
    if habit_id not in done_on(data, cursor):
        cursor -= timedelta(days=1)
    while habit_id in done_on(data, cursor):
        count += 1
        cursor -= timedelta(days=1)
    return count


def open_tasks(data):
    return [t for t in data["tasks"] if not t.get("done")]


def study_minutes(data, since=None, until=None):
    total = 0
    for entry in data["study"]:
        day = date.fromisoformat(entry["date"])
        if since and day < since:
            continue
        if until and day > until:
            continue
        total += entry["minutes"]
    return total


def fmt_minutes(total):
    if total < 60:
        return f"{total} мин"
    hours, minutes = divmod(total, 60)
    return f"{hours} ч {minutes:02d} мин" if minutes else f"{hours} ч"


# --- команды -----------------------------------------------------------------


def cmd_init(args, data):
    if data["habits"] and not args.force:
        print("Привычки уже заведены. Смотри `today`, или добавь свои: `habit add \"...\"`.")
        print("Перезаписать стартовым набором: `init --force`.")
        return
    for name in STARTER_HABITS:
        data["habits"].append({"id": next_id(data["habits"]), "name": name, "created": today_str()})
    save(data)
    print("Готово. Стартовые привычки:")
    for habit in active_habits(data):
        print(f"  {habit['id']}. {habit['name']}")
    print("\nПервые две недели цель одна — не пропустить ни дня отметки.")
    print("Запусти `python3 tracker.py today`.")


def cmd_today(args, data):
    day = parse_day(args.date)
    marked = done_on(data, day)
    label = f"Сегодня, {day.isoformat()}" if day == date.today() else day.isoformat()
    print(f"=== {label} ===\n")

    habits = active_habits(data)
    if not habits:
        print("Привычек нет. Начни с `python3 tracker.py init`.\n")
    else:
        print("Привычки:")
        for habit in habits:
            box = "[x]" if habit["id"] in marked else "[ ]"
            days = streak(data, habit["id"], day)
            tail = f"  🔥 {days}" if days > 1 else ""
            print(f"  {box} {habit['id']}. {habit['name']}{tail}")
        print()

    tasks = open_tasks(data)
    print("Задачи на день (максимум три — остальное шум):")
    if not tasks:
        print("  пусто — добавь: tracker.py task \"...\"")
    for task in tasks[:3]:
        print(f"  [ ] {task['id']}. {task['title']}")
    if len(tasks) > 3:
        print(f"  ... и ещё {len(tasks) - 3} в списке (`tasks`)")
    print()

    minutes = study_minutes(data, since=day, until=day)
    print(f"Учёба за день: {fmt_minutes(minutes)}")
    note = data["notes"].get(day.isoformat())
    if note:
        print(f"Заметка: {note}")


def cmd_done(args, data):
    day = parse_day(args.date)
    key = day.isoformat()
    marked = set(data["habit_log"].get(key, []))
    known = {h["id"] for h in data["habits"]}
    for habit_id in args.ids:
        if habit_id not in known:
            print(f"Нет привычки с id {habit_id}")
            continue
        marked.add(habit_id)
    data["habit_log"][key] = sorted(marked)
    save(data)
    cmd_today(argparse.Namespace(date=args.date), data)


def cmd_undo(args, data):
    key = parse_day(args.date).isoformat()
    marked = set(data["habit_log"].get(key, []))
    for habit_id in args.ids:
        marked.discard(habit_id)
    data["habit_log"][key] = sorted(marked)
    save(data)
    cmd_today(argparse.Namespace(date=args.date), data)


def cmd_habit(args, data):
    if args.action == "add":
        name = " ".join(args.rest).strip()
        if not name:
            raise SystemExit("Нужно название: habit add \"Читать 20 страниц\"")
        habit = {"id": next_id(data["habits"]), "name": name, "created": today_str()}
        data["habits"].append(habit)
        save(data)
        print(f"Добавлено: {habit['id']}. {name}")
    elif args.action == "list":
        for habit in data["habits"]:
            mark = " (в архиве)" if habit.get("archived") else ""
            print(f"  {habit['id']}. {habit['name']}{mark}  🔥 {streak(data, habit['id'])}")
    elif args.action == "rm":
        if not args.rest:
            raise SystemExit("Нужен id: habit rm 3")
        target = int(args.rest[0])
        for habit in data["habits"]:
            if habit["id"] == target:
                habit["archived"] = True
                save(data)
                print(f"В архив: {habit['name']}")
                return
        print(f"Нет привычки с id {target}")


def cmd_task(args, data):
    title = " ".join(args.title).strip()
    if not title:
        raise SystemExit("Нужен текст: task \"Дорешать урок по циклам\"")
    task = {"id": next_id(data["tasks"]), "title": title, "created": today_str(), "done": None}
    data["tasks"].append(task)
    save(data)
    print(f"Задача {task['id']}: {title}")


def cmd_tasks(args, data):
    tasks = data["tasks"] if args.all else open_tasks(data)
    if not tasks:
        print("Задач нет.")
        return
    for task in tasks:
        box = "[x]" if task.get("done") else "[ ]"
        tail = f"  (сделано {task['done']})" if task.get("done") else ""
        print(f"  {box} {task['id']}. {task['title']}{tail}")


def cmd_close(args, data):
    for task in data["tasks"]:
        if task["id"] in args.ids:
            task["done"] = today_str()
            print(f"Готово: {task['title']}")
    save(data)


def cmd_study(args, data):
    if args.minutes <= 0:
        raise SystemExit("Минуты должны быть больше нуля.")
    day = parse_day(args.date)
    data["study"].append({"date": day.isoformat(), "topic": args.topic, "minutes": args.minutes})
    save(data)
    total = study_minutes(data, since=day, until=day)
    print(f"+{args.minutes} мин — {args.topic}. За {day.isoformat()}: {fmt_minutes(total)}")


def cmd_note(args, data):
    text = " ".join(args.text).strip()
    day = parse_day(args.date)
    if not text:
        print(data["notes"].get(day.isoformat(), "(заметки нет)"))
        return
    data["notes"][day.isoformat()] = text
    save(data)
    print("Записано.")


def cmd_week(args, data):
    end = parse_day(args.date)
    start = end - timedelta(days=6)
    days = [start + timedelta(days=i) for i in range(7)]
    habits = active_habits(data)

    print(f"=== Неделя {start.isoformat()} — {end.isoformat()} ===\n")

    if habits:
        header = "".join(WEEKDAYS[d.weekday()].ljust(4) for d in days)
        width = max(len(h["name"]) for h in habits) + 2
        print(" " * width + header)
        for habit in habits:
            row = "".join(
                ("  x " if habit["id"] in done_on(data, d) else "  · ") for d in days
            )
            hits = sum(1 for d in days if habit["id"] in done_on(data, d))
            print(habit["name"].ljust(width) + row + f" {hits}/7")
        print()

    minutes = study_minutes(data, since=start, until=end)
    by_topic = {}
    for entry in data["study"]:
        day = date.fromisoformat(entry["date"])
        if start <= day <= end:
            by_topic[entry["topic"]] = by_topic.get(entry["topic"], 0) + entry["minutes"]
    print(f"Учёба за неделю: {fmt_minutes(minutes)}  (в среднем {fmt_minutes(minutes // 7)} в день)")
    for topic, total in sorted(by_topic.items(), key=lambda kv: -kv[1]):
        print(f"  {topic}: {fmt_minutes(total)}")

    closed = [t for t in data["tasks"] if t.get("done") and start <= date.fromisoformat(t["done"]) <= end]
    print(f"\nЗакрыто задач: {len(closed)}")
    for task in closed:
        print(f"  + {task['title']}")
    still_open = open_tasks(data)
    if still_open:
        print(f"Осталось открытых: {len(still_open)}")

    notes = [(d.isoformat(), data["notes"][d.isoformat()]) for d in days if d.isoformat() in data["notes"]]
    if notes:
        print("\nЗаметки:")
        for day_str, text in notes:
            print(f"  {day_str}: {text}")

    print("\n--- Обзор недели, ответь себе на три вопроса ---")
    print("  1. Что реально сдвинулось?")
    print("  2. Где сорвался и почему именно там?")
    print("  3. Одно изменение на следующую неделю. Одно, не пять.")


# --- CLI ---------------------------------------------------------------------


def build_parser():
    parser = argparse.ArgumentParser(
        prog="tracker.py",
        description="Трекер учёбы и жизни: привычки, задачи, часы учёбы, недельный обзор.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="создать стартовый набор привычек")
    p.add_argument("--force", action="store_true", help="перезаписать, даже если привычки уже есть")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("today", help="экран дня")
    p.add_argument("--date", help="YYYY-MM-DD, yesterday или смещение вида -1")
    p.set_defaults(func=cmd_today)

    p = sub.add_parser("done", help="отметить привычку(и) по id")
    p.add_argument("ids", nargs="+", type=int)
    p.add_argument("--date")
    p.set_defaults(func=cmd_done)

    p = sub.add_parser("undo", help="снять отметку привычки")
    p.add_argument("ids", nargs="+", type=int)
    p.add_argument("--date")
    p.set_defaults(func=cmd_undo)

    p = sub.add_parser("habit", help="add / list / rm")
    p.add_argument("action", choices=["add", "list", "rm"])
    p.add_argument("rest", nargs="*")
    p.set_defaults(func=cmd_habit)

    p = sub.add_parser("task", help="добавить задачу")
    p.add_argument("title", nargs="+")
    p.set_defaults(func=cmd_task)

    p = sub.add_parser("tasks", help="список задач")
    p.add_argument("--all", action="store_true", help="включая выполненные")
    p.set_defaults(func=cmd_tasks)

    p = sub.add_parser("close", help="закрыть задачу(и) по id")
    p.add_argument("ids", nargs="+", type=int)
    p.set_defaults(func=cmd_close)

    p = sub.add_parser("study", help="записать время учёбы")
    p.add_argument("topic")
    p.add_argument("minutes", type=int)
    p.add_argument("--date")
    p.set_defaults(func=cmd_study)

    p = sub.add_parser("note", help="заметка дня (без текста — показать)")
    p.add_argument("text", nargs="*")
    p.add_argument("--date")
    p.set_defaults(func=cmd_note)

    p = sub.add_parser("week", help="недельный обзор")
    p.add_argument("--date", help="последний день недели, по умолчанию сегодня")
    p.set_defaults(func=cmd_week)

    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        args.func(args, load())
    except BrokenPipeError:
        # вывод оборвали через `| head` или `| less` — это не ошибка
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())

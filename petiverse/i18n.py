RU = {
    "My Pets": "Библиотека",
    "Active Pets": "На рабочем столе",
    "Import": "Импорт",
    "Settings": "Настройки",
    "Pick a companion and bring it onto your desktop.": "Выберите питомца и поселите его на рабочем столе.",
    "Manage each companion on your desktop.": "Управляйте каждым питомцем отдельно.",
    "Add a Codex or PetDex companion to your library.": "Добавьте в библиотеку питомца Codex или PetDex.",
    "Choose how Petiverse runs on your computer.": "Настройте работу Petiverse на вашем компьютере.",
    "Add to desktop": "На рабочий стол",
    "Size": "Размер",
    "Activity": "Активность",
    "Remove": "Удалить",
    "Show": "Показать",
    "Hide": "Скрыть",
    "Hide all pets": "Скрыть всех",
    "Show all pets": "Показать всех",
    "Open Petiverse": "Открыть Petiverse",
    "Quit": "Выйти",
    "Built-in pet": "Встроенный питомец",
    "Imported pet": "Импортированный питомец",
    "Hidden": "Скрыт",
    "Paused for fullscreen": "Пауза в полноэкранном режиме",
    "On desktop": "На рабочем столе",
    "No active pets": "На рабочем столе пока пусто",
    "Choose a pet from your library to get started.": "Добавьте питомца из библиотеки.",
    "Open library": "Открыть библиотеку",
    "Drop a pet package here": "Перетащите сюда пакет питомца",
    "ZIP, JSON or a folder containing pet.json": "ZIP, JSON или папка с pet.json",
    "Choose file": "Выбрать файл",
    "Choose folder": "Выбрать папку",
    "Local Codex pets": "Питомцы из Codex",
    "Import selected": "Импортировать выбранных",
    "Select pets to copy to your Petiverse library.": "Выберите питомцев, которых хотите скопировать в Petiverse.",
    "Cancel": "Отмена",
    "No local Codex pets were found.": "Локальные питомцы Codex не найдены.",
    "Pet packages (*.zip *.json)": "Пакеты питомцев (*.zip *.json)",
    "Importing pets…": "Импорт питомцев…",
    "Imported {count} pet(s).": "Импортировано питомцев: {count}.",
    "Import failed": "Ошибка импорта",
    "The active pet limit is {limit}.": "Достигнут лимит активных питомцев: {limit}.",
    "Remove {name} from the library and desktop?": "Удалить {name} из библиотеки и с рабочего стола?",
    "Could not remove the pet.": "Не удалось удалить питомца.",
    "Some library entries could not be loaded.": "Часть библиотеки не загрузилась.",
    "Settings were unreadable. Default values were restored.": "Не удалось прочитать настройки. Восстановлены значения по умолчанию.",
    "Could not save settings.": "Не удалось сохранить настройки.",
    "Could not change Windows startup.": "Не удалось изменить автозапуск Windows.",
    "General": "Общие",
    "Desktop behavior": "Рабочий стол",
    "Language": "Язык",
    "Start with Windows": "Запускать вместе с Windows",
    "Sound volume": "Громкость",
    "Random action frequency": "Частота случайных действий",
    "Default pet size": "Размер по умолчанию",
    "Active pet limit": "Лимит активных питомцев",
    "Always on top": "Поверх всех окон",
    "Click-through": "Сквозные клики",
    "Power saving": "Энергосбережение",
    "Hide during fullscreen apps": "Скрывать в полноэкранном режиме",
    "Allow the mouse to pass through every pet.": "Клики мышью проходят сквозь всех питомцев.",
    "Lower the animation and movement refresh rate.": "Снижает частоту обновления анимации и движения.",
    "Windows only": "Доступно в Windows",
    "px": "пкс",
    "{count} active": "Активных: {count}",
    "Petiverse is already running. Check the system tray.": "Petiverse уже запущен. Проверьте системный трей.",
}

IMPORT_ERRORS = {
    "size": (
        "The package exceeds the size limit.",
        "Пакет превышает допустимый размер.",
    ),
    "path": (
        "The package contains an invalid file path.",
        "Пакет содержит недопустимый путь к файлу.",
    ),
    "manifest": (
        "A single valid pet manifest is required.",
        "Требуется один корректный манифест питомца.",
    ),
    "missing": (
        "The manifest or sprite sheet is missing.",
        "Не найден манифест или файл спрайтов.",
    ),
    "archive": (
        "The ZIP is damaged or contains unsupported entries.",
        "Архив повреждён или содержит недопустимые записи.",
    ),
    "dimensions": (
        "Use a 1536×1872 or 1536×2288 sprite sheet matching its version.",
        "Нужен лист спрайтов 1536×1872 или 1536×2288, соответствующий версии.",
    ),
    "image": (
        "The sprite sheet must be a single PNG or WebP image.",
        "Лист спрайтов должен быть одним изображением PNG или WebP.",
    ),
    "transparency": (
        "The sprite sheet needs a transparent background.",
        "Для листа спрайтов нужен прозрачный фон.",
    ),
    "idle": ("The first idle frame is empty.", "Первый кадр ожидания пуст."),
    "type": ("Choose a folder, ZIP or JSON file.", "Выберите папку, ZIP или JSON."),
    "read": ("The package could not be read.", "Не удалось прочитать пакет."),
    "storage": (
        "The package could not be saved to the library.",
        "Не удалось сохранить пакет в библиотеке.",
    ),
}


def translate(language: str, key: str, **values) -> str:
    label = RU.get(key, key) if language == "ru" else key
    return label.format(**values) if values else label


def import_error(language: str, key: str) -> str:
    return IMPORT_ERRORS.get(key, IMPORT_ERRORS["read"])[language == "ru"]

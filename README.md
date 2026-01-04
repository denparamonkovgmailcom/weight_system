# Весовая система

## Структура проекта
/весовая_система
│
├── /instance # Папка для файлов БД
│ └── weight.db # SQLite-база данных
│
├── /static # Статические файлы
│ ├── /css # Стили
│ │ └── styles.css # Основные стили
│ └── /js # Скрипты
│ └── main.js # Основной JavaScript
│
├── /templates # Шаблоны Flask
│ ├── /auth # Авторизация
│ │ ├── login.html # Страница входа
│ │ └── register.html # Регистрация
│ ├── /reference # Справочники
│ │ ├── edit.html # Редактирование
│ │ └── manage.html # Управление
│ ├── /templates # Шаблоны отчетов
│ │ ├── edit.html # Редактор
│ │ └── list.html # Список
│ ├── base.html # Базовый шаблон
│ ├── index.html # Главная страница
│ └── settings.html # Настройки
│
├── app.py # Основное приложение
├── app_settings.json # Настройки в JSON
└── requirements.txt # Зависимости Python

## Запуск проекта
1. Установите зависимости:
   ```bash
   pip install -r requirements.txt

### 2. Файл `ARCHITECTURE.md` (детальная структура)
```markdown
# Архитектура приложения

## Модели данных
- `User` - пользователи системы
- `WeightRecord` - записи взвешиваний
- `ReportTemplate` - шаблоны отчетов
- `ReferenceCategory` - категории справочников
- `ReferenceItem` - элементы справочников

## Компоненты
1. **Ядро** (`app.py`):
   - Конфигурация Flask
   - Маршруты (роуты)
   - Инициализация БД

2. **Шаблоны**:
   - Наследование от `base.html`
   - Подключение статики через `static/`

3. **Статика**:
   - CSS: Bootstrap 5 + кастомные стили
   - JS: CKEditor + кастомные скрипты

## Взаимодействие
```mermaid
graph TD
    A[Клиент] --> B[Flask]
    B --> C[База данных SQLite]
    B --> D[Шаблоны Jinja2]
    D --> E[Статические файлы]
# Рой дронов: совместное обследование территории и поиск объектов

**Пояснение:** группа дронов с ограниченной дальностью связи и обзора обследует неизвестную карту и ищет на ней цели (пример задачи – поисково-спасательная операция). Проект выполнен в рамках курса по мультиагентным системам (БГУ, 2026).

## Назначение проекта

Проект позволяет сравнить в одинаковых условиях четыре стратегии координации роя:

| Стратегия | Описание |
| --- | --- |
| Случайное блуждание | Дроны движутся случайно, без памяти и обмена данными |
| Стигмергия | Непрямая координация через цифровые феромоны, оставляемые в ячейках карты |
| Разделение на зоны | Территория делится на зоны, дроны обмениваются картами при контакте в радиусе связи |

Дополнительно моделируются потеря связи, выход дронов из строя и самовосстановление строя. Решения каждый дрон принимает исходя из полученной на местности информации и в стратегиях стигмергия и разделение на зоны по сообщениям от других активных дронов. Стайное движение по модели Boids может работать с каждой из стратегий.

## Основные возможности и функционал

* Визуализация поведения агентов в реальном времени (Pygame), панель управления параметрами и панель показателей (статистика), в которой отображаются:
  * Стратегия (одна из четырёх реализованных);
  * Количество активных дронов;
  * Время работы симуляции;
  * Количество обнаруженных целей (в формате `<целей найдено> / <всего целей>`);
  * Текущее состояние симуляции (например, «ПАУЗА»).
* Настройка числа дронов и их параметров, таких как:
  * Скорость;
  * Радиус видимости сенсора сканирования;
  * Радиус связи с другими дронами;
  * Интервал обмена данными с другими дронами;
  * Вероятность выхода дрона из строя;
  * Длительность защиты от выхода дрона из строя на старте;
  * Число целей, стратегия, сид инициализации целей.
*  Управление симуляцией (кнопки «Продолжить», «Применить / старт», «Перезапуск») и справка о интрсукциях управления программой ("Space - пауза", "Esc - выход из программы", "Применить - только на паузе") 
* Каждая конфигурация системы может быть запущена не менее 10 раз с разными начальными значениями генератора.
* Исследуемая масштабируемость: не менее 3 значений числа агентов.
* Воспроизведение и сохранение результатов симуляции в формате `CSV`.
* Все перечисленные возможности можно настраивать с помощью разработанного GUI. параметры дронов могут также допольнительно задаваться с помощью аргументов командной строки (например `python main.py --drones 15 --strategy stigmergy --seed 42`) или в конфигурации файла `config.py`

## Требования к компьютеру

- ОС: Windows 10/11, Linux или macOS;
- Python 3.10 или новее;
- процессор с 2 ядрами, 4 ГБ оперативной памяти;
- монитор с разрешением не менее 1280×720;
- видеокарта с поддержкой 3D не требуется.

Используемое программное обеспечение является только бесплатным и с открытым исходным кодом. Платные сервисы и облачные API не применяются, подключение к интернету нужно только для установки зависимостей.

## Установка

```bash
# 1. Клонировать репозиторий
cd <путь/к/папке>
git clone https://github.com/egormakovskyy/Drone-swarm-collaborative-area-surveying-and-object-searching.git

# 2. Создать и активировать виртуальное окружение
python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows (PowerShell):
.venv\Scripts\Activate.ps1

# 3. Установить зависимости с зафиксированными версиями
pip install -r requirements.txt
```

## Запуск демонстрации

Симуляция запускается одной командой:

```bash
python src/main.py
```

## Запуск экспериментов

```bash
python experiments/run_experiments.py
```

Эксперименты сравнивают все стратегии по не менее чем трём метрикам при трёх и более значениях числа дронов, каждая конфигурация запускается не менее 10 раз с разными значениями сидов генераторации. Исходные данные сохраняются в `results/` в формате CSV, каждый график из пояснительной записки строится скриптом из `experiments/`:

```bash
python experiments/make_plots.py   
```

## Тесты

```bash
pytest tests/
```

Автоматические тесты (не менее 5) проверяют ключевую логику: перечислить, например движение и столкновения со стенами, радиус обзора и связи, испарение феромонов, слияние карт, перераспределение зон после отказа.

## Структура репозитория

```text
.
├── src/               # исходный код симулятора (main.py, config.py, world.py,
│                      # drone.py, strategies.py, render.py, ui.py)
├── experiments/       # скрипты экспериментов и построения графиков
├── results/           # исходные данные экспериментов (CSV)
├── docs/              # пояснительная записка, диаграммы, презентация
├── tests/             # автоматические тесты
├── .gitignore         # исключения для Git (кэш Python, окружение и т.д.)
├── requirements.txt   # список зависимостей Python
├── LICENSE            # лицензия MIT
└── README.md
```

Структура модулей `src`: 
* `config` – параметры, 
* `world` – модель среды, 
* `drone` – агент, 
* `strategies` – реестр `STRATEGIES` с четырьмя стратегиями, 
* `render` – отрисовка, 
* `ui` – панель управления.

Код полностью соответствует стандарту [PEP 8](https://peps.python.org/pep-0008/), функции и классы агентов документированы.
 
## Состав команды и роли

| Участник | Роль | Зона ответственности |
| --- | --- | --- |
| Лавшук И. С.  | Роль X     |  |
| Маковский Е. В. | Роль X   |  |
| Романчик Е. С. | Роль X  |  |
| Смолич Ф. А. | Роль X   |  |
| Цуканов А. С. | Роль X |  |

## Лицензия

Проект распространяется по лицензии [**MIT**](https://opensource.org/license/mit). 

```text
MIT License

Copyright (c) 2026 Lavshuk I.S., Makovski E.V., Romanchik E.S., Smolich F.A., Tsukanov A.S.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

Используемые сторонние компоненты: Python ([PSF License](https://docs.python.org/ru/3.13/license.html#history-and-license)), Pygame ([GNU LGPL 2.1](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html)), Matplotlib ([PSF-based License](https://matplotlib.org/stable/project/license.html)).
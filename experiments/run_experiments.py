"""@file
@brief Точка входа в меню экспериментов.
"""

# experiments/run_experiments.py
import sys
import os

# Добавляем папку src в sys.path, чтобы импорты работали
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))

from experiments.window import run_window
from experiments.dt_test import run_dt_test

def main():
    """@brief Открывает меню или запускает сравнение шагов времени при передаче флага --dt-test."""
    if "--dt-test" in sys.argv:
        run_dt_test()
        return
    run_window()

if __name__ == "__main__":
    main()
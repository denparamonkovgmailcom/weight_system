"""
Главное GUI приложение с единым интерфейсом на tkinter.
Содержит вкладки для всех модулей системы (Analyzer, Display, KPO, Scale).
"""
import sys
import io
from tkinter import *
from tkinter import ttk

# Настройка кодировки вывода
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# Импорт модулей
from modules.kpo import KPOControlTab


class MainApplication:
    """
    Главное приложение с единым GUI интерфейсом.
    Использует ttk.Notebook для организации модулей во вкладки.
    """
    
    def __init__(self, root):
        """
        Инициализация главного приложения.
        
        Args:
            root: Корневое окно Tkinter
        """
        self.root = root
        self.root.title("Весовая система - Управление")
        self.root.geometry("900x750")
        
        # Создание главного Notebook для модулей
        self.main_notebook = ttk.Notebook(self.root)
        self.main_notebook.pack(expand=1, fill="both", padx=5, pady=5)
        
        # Инициализация модулей
        self.init_modules()
    
    def init_modules(self):
        """Инициализация всех модулей системы"""
        
        # Модуль KPO
        kpo_frame = ttk.Frame(self.main_notebook)
        self.main_notebook.add(kpo_frame, text="KPO")
        self.kpo_module = KPOControlTab(kpo_frame)
        
        # TODO: Добавить другие модули здесь
        # Модуль Analyzer
        # analyzer_frame = ttk.Frame(self.main_notebook)
        # self.main_notebook.add(analyzer_frame, text="Analyzer")
        # self.analyzer_module = AnalyzerTab(analyzer_frame)
        
        # Модуль Display
        # display_frame = ttk.Frame(self.main_notebook)
        # self.main_notebook.add(display_frame, text="Display")
        # self.display_module = DisplayTab(display_frame)
        
        # Модуль Scale
        # scale_frame = ttk.Frame(self.main_notebook)
        # self.main_notebook.add(scale_frame, text="Scale")
        # self.scale_module = ScaleTab(scale_frame)


def main():
    """Точка входа в приложение"""
    root = Tk()
    app = MainApplication(root)
    root.mainloop()


if __name__ == "__main__":
    main()


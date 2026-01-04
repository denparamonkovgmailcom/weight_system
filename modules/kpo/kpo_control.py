import serial
import serial.tools.list_ports
from tkinter import *
from tkinter import ttk, messagebox, scrolledtext
import threading
import time
import sys
import io
import pyperclip

# Настройка кодировки вывода
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')


class KPOControlTab:
    """
    Модуль управления КПО-1.02 для интеграции в общий GUI.
    Принимает родительский frame вместо создания собственного окна.
    """
    
    def __init__(self, parent_frame):
        """
        Инициализация модуля KPO.
        
        Args:
            parent_frame: Родительский frame (ttk.Frame), куда будет встроен интерфейс
        """
        self.parent_frame = parent_frame
        self.serial_port = None
        self.relay_states = [False] * 6
        self.key_states = [False] * 4
        self.sensor_states = [False] * 6
        self.reader_mode = False
        self.reader_thread = None
        
        # Инициализация списков для элементов интерфейса
        self.relay_status_labels = []
        self.key_status_labels = []
        self.sensor_status_labels = []
        self.relay_labels = []
        self.key_labels = []
        self.sensor_labels = []
        
        # Таблица CRC
        self.crc_table = [
            0x00, 0x5E, 0xBC, 0xE2, 0x61, 0x3F, 0xDD, 0x83, 0xC2, 0x9C, 0x7E, 0x20, 0xA3, 0xFD, 0x1F, 0x41,
            0x9D, 0xC3, 0x21, 0x7F, 0xFC, 0xA2, 0x40, 0x1E, 0x5F, 0x01, 0xE3, 0xBD, 0x3E, 0x60, 0x82, 0xDC,
            0x23, 0x7D, 0x9F, 0xC1, 0x42, 0x1C, 0xFE, 0xA0, 0xE1, 0xBF, 0x5D, 0x03, 0x80, 0xDE, 0x3C, 0x62,
            0xBE, 0xE0, 0x02, 0x5C, 0xDF, 0x81, 0x63, 0x3D, 0x7C, 0x22, 0xC0, 0x9E, 0x1D, 0x43, 0xA1, 0xFF,
            0x46, 0x18, 0xFA, 0xA4, 0x27, 0x79, 0x9B, 0xC5, 0x84, 0xDA, 0x38, 0x66, 0xE5, 0xBB, 0x59, 0x07,
            0xDB, 0x85, 0x67, 0x39, 0xBA, 0xE4, 0x06, 0x58, 0x19, 0x47, 0xA5, 0xFB, 0x78, 0x26, 0xC4, 0x9A,
            0x65, 0x3B, 0xD9, 0x87, 0x04, 0x5A, 0xB8, 0xE6, 0xA7, 0xF9, 0x1B, 0x45, 0xC6, 0x98, 0x7A, 0x24,
            0xF8, 0xA6, 0x44, 0x1A, 0x99, 0xC7, 0x25, 0x7B, 0x3A, 0x64, 0x86, 0xD8, 0x5B, 0x05, 0xE7, 0xB9,
            0x8C, 0xD2, 0x30, 0x6E, 0xED, 0xB3, 0x51, 0x0F, 0x4E, 0x10, 0xF2, 0xAC, 0x2F, 0x71, 0x93, 0xCD,
            0x11, 0x4F, 0xAD, 0xF3, 0x70, 0x2E, 0xCC, 0x92, 0xD3, 0x8D, 0x6F, 0x31, 0xB2, 0xEC, 0x0E, 0x50,
            0xAF, 0xF1, 0x13, 0x4D, 0xCE, 0x90, 0x72, 0x2C, 0x6D, 0x33, 0xD1, 0x8F, 0x0C, 0x52, 0xB0, 0xEE,
            0x32, 0x6C, 0x8E, 0xD0, 0x53, 0x0D, 0xEF, 0xB1, 0xF0, 0xAE, 0x4C, 0x12, 0x91, 0xCF, 0x2D, 0x73,
            0xCA, 0x94, 0x76, 0x28, 0xAB, 0xF5, 0x17, 0x49, 0x08, 0x56, 0xB4, 0xEA, 0x69, 0x37, 0xD5, 0x8B,
            0x57, 0x09, 0xEB, 0xB5, 0x36, 0x68, 0x8A, 0xD4, 0x95, 0xCB, 0x29, 0x77, 0xF4, 0xAA, 0x48, 0x16,
            0xE9, 0xB7, 0x55, 0x0B, 0x88, 0xD6, 0x34, 0x6A, 0x2B, 0x75, 0x97, 0xC9, 0x4A, 0x14, 0xF6, 0xA8,
            0x74, 0x2A, 0xC8, 0x96, 0x15, 0x4B, 0xA9, 0xF7, 0xB6, 0xE8, 0x0A, 0x54, 0xD7, 0x89, 0x6B, 0x35
        ]

        # Создание интерфейса
        self.setup_ui()
        
        # Запуск периодического обновления состояния
        self.update_status_periodically()

    def setup_ui(self):
        """Создание интерфейса модуля"""
        # Настройка COM-порта
        self.setup_com_port_frame()
        
        # Панель вкладок
        self.notebook = ttk.Notebook(self.parent_frame)
        
        # Создание вкладок
        self.create_relay_tab()
        self.create_key_tab()
        self.create_sensor_tab()
        self.create_reader_tab()
        self.create_manual_tab()
        
        self.notebook.pack(expand=1, fill="both", padx=5, pady=5)
        
        # Лог сообщений
        self.setup_log_frame()
        
        # Статусная панель
        self.setup_status_frame()

    def setup_com_port_frame(self):
        frame = LabelFrame(self.parent_frame, text="Настройка COM-порта")
        frame.pack(fill=X, padx=5, pady=5)

        # Выбор порта
        Label(frame, text="Порт:").grid(row=0, column=0, padx=5, pady=2)
        self.port_combobox = ttk.Combobox(frame, values=[port.device for port in serial.tools.list_ports.comports()])
        self.port_combobox.grid(row=0, column=1, padx=5, pady=2)

        # Скорость
        Label(frame, text="Скорость:").grid(row=1, column=0, padx=5, pady=2)
        self.baud_combobox = ttk.Combobox(frame, values=[9600, 19200, 38400, 57600, 115200])
        self.baud_combobox.set(9600)
        self.baud_combobox.grid(row=1, column=1, padx=5, pady=2)

        # Кнопки подключения
        self.connect_button = Button(frame, text="Подключиться", command=self.connect_serial)
        self.connect_button.grid(row=2, column=0, columnspan=2, pady=5)

    def create_relay_tab(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="Реле R1-R6")
        
        Label(frame, text="Управление реле:").grid(row=0, column=0, columnspan=3, pady=5)
        
        for i in range(6):
            relay_num = i + 1
            frm = Frame(frame)
            frm.grid(row=1 + i//3, column=i%3, padx=5, pady=5)
            
            Label(frm, text=f"Реле R{relay_num}:").pack(side=LEFT)
            
            Button(frm, text="Вкл", command=lambda n=relay_num: self.send_relay_command(n, True)).pack(side=LEFT, padx=2)
            Button(frm, text="Выкл", command=lambda n=relay_num: self.send_relay_command(n, False)).pack(side=LEFT, padx=2)
            
            lbl = Label(frm, text="⚪", fg="gray")
            lbl.pack(side=LEFT, padx=5)
            self.relay_status_labels.append(lbl)
        
        Button(frame, text="Вкл все", command=self.all_relays_on).grid(row=3, column=0, pady=5)
        Button(frame, text="Выкл все", command=self.all_relays_off).grid(row=3, column=1, pady=5)
        Button(frame, text="Сброс", command=lambda: self.send_command(":01m137")).grid(row=3, column=2, pady=5)
        Button(frame, text="Состояние", command=lambda: self.send_command(":01MDF")).grid(row=4, column=0, columnspan=3, pady=5)

    def create_key_tab(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="Ключи K1-K4")
        
        Label(frame, text="Управление ключами:").grid(row=0, column=0, columnspan=2, pady=5)
        
        for i in range(4):
            key_num = i + 1
            frm = Frame(frame)
            frm.grid(row=1 + i//2, column=i%2, padx=10, pady=5)
            
            Label(frm, text=f"Ключ K{key_num}:").pack(side=LEFT)
            
            Button(frm, text="Вкл", command=lambda n=key_num: self.send_key_command(n, True)).pack(side=LEFT, padx=2)
            Button(frm, text="Выкл", command=lambda n=key_num: self.send_key_command(n, False)).pack(side=LEFT, padx=2)
            
            lbl = Label(frm, text="⚪", fg="gray")
            lbl.pack(side=LEFT, padx=5)
            self.key_status_labels.append(lbl)
        
        Button(frame, text="Сброс", command=lambda: self.send_command(":01m2D5")).grid(row=3, column=0, columnspan=2, pady=5)
        Button(frame, text="Состояние", command=lambda: self.send_command(":01MDF")).grid(row=4, column=0, columnspan=2, pady=5)

    def create_sensor_tab(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="Датчики S1-S6")
        
        Label(frame, text="Датчики положения:").grid(row=0, column=0, columnspan=3, pady=5)
        
        for i in range(6):
            frm = Frame(frame)
            frm.grid(row=1 + i//3, column=i%3, padx=5, pady=5)
            Label(frm, text=f"S{i+1}:").pack(side=LEFT)
            lbl = Label(frm, text="⚪", fg="gray")
            lbl.pack(side=LEFT, padx=5)
            self.sensor_status_labels.append(lbl)
        
        Label(frame, text="Режим опроса:").grid(row=3, column=0, columnspan=3, pady=5)
        
        Button(frame, text="Ручной", command=lambda: self.send_command(":01K04L62")).grid(row=4, column=0)
        Button(frame, text="По изменению", command=lambda: self.send_command(":01GSC8")).grid(row=4, column=1)
        Button(frame, text="Авто", command=lambda: self.send_command(":01GI2B")).grid(row=4, column=2)
        
        frm = Frame(frame)
        frm.grid(row=5, column=0, columnspan=3, pady=5)
        Label(frm, text="Период (сек):").pack(side=LEFT)
        self.period_entry = Entry(frm, width=5)
        self.period_entry.pack(side=LEFT, padx=5)
        Button(frm, text="Установить", command=self.set_polling_period).pack(side=LEFT)
        
        Button(frame, text="Запросить", command=lambda: self.send_command(":01s7E")).grid(row=6, column=0, columnspan=3, pady=5)

    def create_reader_tab(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="Считыватели")
        
        # Конфигурация считывателя
        config_frame = LabelFrame(frame, text="Конфигурация")
        config_frame.pack(fill=X, padx=5, pady=5)
        
        # Режим опроса
        Label(config_frame, text="Режим:").grid(row=0, column=0, sticky="e")
        self.reader_mode_var = StringVar(value="Ручной")
        OptionMenu(config_frame, self.reader_mode_var, "Ручной", "Авто", command=self.set_reader_mode).grid(row=0, column=1, sticky="w")
        
        # Полярность
        Label(config_frame, text="Полярность:").grid(row=1, column=0, sticky="e")
        self.polarity_var = StringVar(value="1")
        OptionMenu(config_frame, self.polarity_var, "1", "0", command=self.set_polarity).grid(row=1, column=1, sticky="w")
        
        # Интерфейс
        Label(config_frame, text="Интерфейс:").grid(row=2, column=0, sticky="e")
        self.interface_var = StringVar(value="Wiegand26")
        OptionMenu(config_frame, self.interface_var, "Wiegand26", "1-Wire", command=self.set_interface).grid(row=2, column=1, sticky="w")
        
        # Управление опросом
        Button(config_frame, text="Запрет опроса", command=lambda: self.send_command(":01PHF7")).grid(row=3, column=0, pady=5)
        Button(config_frame, text="Разрешить опрос", command=lambda: self.send_command(":01PL96")).grid(row=3, column=1, pady=5)
        
        # Чтение карты
        card_frame = LabelFrame(frame, text="Чтение карты")
        card_frame.pack(fill=X, padx=5, pady=5)
        
        self.read_card_btn = Button(card_frame, text="Режим чтения", command=self.toggle_reader_mode)
        self.read_card_btn.pack(pady=5)
        
        Label(card_frame, text="Номер карты:").pack()
        self.card_entry = Entry(card_frame, font=('Arial', 12), state='readonly')
        self.card_entry.pack(fill=X, padx=5, pady=5)
        
        Button(card_frame, text="Копировать", command=self.copy_card_number).pack(pady=5)

    def create_manual_tab(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="Ручной ввод")
        
        # Поле ввода команды
        Label(frame, text="Введите команду:").pack(pady=5)
        self.cmd_entry = Entry(frame, width=30)
        self.cmd_entry.pack(pady=5)
        
        # Кнопки
        btn_frame = Frame(frame)
        btn_frame.pack(pady=5)
        
        Button(btn_frame, text="Отправить", command=self.send_manual_command).pack(side=LEFT, padx=5)
        Button(btn_frame, text="Вставить", command=self.paste_command).pack(side=LEFT, padx=5)
        Button(btn_frame, text="Очистить", command=lambda: self.cmd_entry.delete(0, END)).pack(side=LEFT, padx=5)
        
        # Примеры команд с прокруткой
        Label(frame, text="Примеры команд:").pack(pady=5)
        
        self.cmd_examples = scrolledtext.ScrolledText(frame, height=10, width=50)
        self.cmd_examples.pack(pady=5, padx=5, fill=BOTH, expand=True)
        
        examples = [
            "=== Реле ===",
            ":01R01H57  # Вкл R1",
            ":01R01L36  # Выкл R1",
            ":01R02H56  # Вкл R2",
            ":01R02L37  # Выкл R2",
            ":01R03H55  # Вкл R3",
            ":01R03L38  # Выкл R3",
            ":01R04H54  # Вкл R4",
            ":01R04L39  # Выкл R4",
            ":01R05H53  # Вкл R5",
            ":01R05L3A  # Выкл R5",
            ":01R06H52  # Вкл R6",
            ":01R06L3B  # Выкл R6",
            "",
            "=== Ключи ===",
            ":01K01HFC  # Вкл K1",
            ":01K01L9D  # Выкл K1",
            ":01K02HFB  # Вкл K2",
            ":01K02L9E  # Выкл K2",
            ":01K03HFA  # Вкл K3",
            ":01K03L9F  # Выкл K3",
            ":01K04HF9  # Вкл K4",
            ":01K04LA0  # Выкл K4",
            "",
            "=== Датчики ===",
            ":01s7E     # Запрос состояния",
            ":01GSC8    # Режим по изменению",
            ":01GI2B    # Авторежим",
            ":01t0C99   # Период 0.5 сек",
            "",
            "=== Считыватели ===",
            ":01W3C     # Прочитать карту",
            ":01JS41    # Авторежим опроса",
            ":01JMC3    # Ручной режим",
            ":01PHF7    # Запрет опроса",
            ":01PL96    # Разрешить опрос",
            ":01vH9C    # Полярность 1",
            ":01vLFD    # Полярность 0",
            ":01NLA6    # Wiegand26",
            ":01NHC7    # 1-Wire",
            "",
            "=== Системные ===",
            ":01MDF     # Состояние реле/ключей",
            ":01m137    # Сброс реле",
            ":01m2D5    # Сброс ключей"
        ]
        
        self.cmd_examples.insert(END, "\n".join(examples))
        self.cmd_examples.config(state=DISABLED)
        
        Button(frame, text="Копировать пример", command=self.copy_example).pack(pady=5)

    def setup_log_frame(self):
        frame = LabelFrame(self.parent_frame, text="Лог сообщений")
        frame.pack(fill=BOTH, expand=True, padx=5, pady=5)

        self.log_text = Text(frame, height=8, state=DISABLED)
        scrollbar = Scrollbar(frame, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        
        scrollbar.pack(side=RIGHT, fill=Y)
        self.log_text.pack(fill=BOTH, expand=True)

    def setup_status_frame(self):
        frame = LabelFrame(self.parent_frame, text="Текущее состояние")
        frame.pack(fill=X, padx=5, pady=5)
        
        # Реле
        Label(frame, text="Реле:").grid(row=0, column=0, sticky="e", padx=5)
        for i in range(6):
            lbl = Label(frame, text=f"R{i+1}", width=3, relief="ridge")
            lbl.grid(row=0, column=i+1, padx=2)
            self.relay_labels.append(lbl)
        
        # Ключи
        Label(frame, text="Ключи:").grid(row=1, column=0, sticky="e", padx=5)
        for i in range(4):
            lbl = Label(frame, text=f"K{i+1}", width=3, relief="ridge")
            lbl.grid(row=1, column=i+1, padx=2)
            self.key_labels.append(lbl)
        
        # Датчики
        Label(frame, text="Датчики:").grid(row=2, column=0, sticky="e", padx=5)
        for i in range(6):
            lbl = Label(frame, text=f"S{i+1}", width=3, relief="ridge")
            lbl.grid(row=2, column=i+1, padx=2)
            self.sensor_labels.append(lbl)

    def update_status_periodically(self):
        """Периодическое обновление состояния"""
        self.update_status_indicators()
        if self.serial_port and self.serial_port.is_open:
            self.send_command(":01MDF")  # Запрос состояния реле/ключей
            self.send_command(":01s7E")  # Запрос состояния датчиков
        
        # Повторяем каждую секунду
        root = self.parent_frame.winfo_toplevel()
        root.after(1000, self.update_status_periodically)

    def update_status_indicators(self):
        """Обновление индикаторов состояния"""
        for i, state in enumerate(self.relay_states):
            self.relay_labels[i].config(bg="green" if state else "red")
            self.relay_status_labels[i].config(text="🟢" if state else "🔴")
        
        for i, state in enumerate(self.key_states):
            self.key_labels[i].config(bg="green" if state else "red")
            self.key_status_labels[i].config(text="🟢" if state else "🔴")
        
        for i, state in enumerate(self.sensor_states):
            self.sensor_labels[i].config(bg="green" if state else "red")
            self.sensor_status_labels[i].config(text="🟢" if state else "🔴")

    def toggle_reader_mode(self):
        """Переключение режима чтения карт"""
        self.reader_mode = not self.reader_mode
        if self.reader_mode:
            self.read_card_btn.config(text="Остановить чтение", bg="red")
            self.start_reading_cards()
        else:
            self.read_card_btn.config(text="Режим чтения", bg="SystemButtonFace")
            self.stop_reading_cards()

    def start_reading_cards(self):
        """Запуск потока чтения карт"""
        if self.reader_thread is None:
            self.reader_thread = threading.Thread(target=self.read_cards_loop, daemon=True)
            self.reader_thread.start()

    def stop_reading_cards(self):
        """Остановка потока чтения карт"""
        self.reader_thread = None

    def read_cards_loop(self):
        """Цикл чтения карт"""
        while self.reader_mode and self.serial_port and self.serial_port.is_open:
            self.send_command(":01W3C")
            time.sleep(0.5)

    def set_reader_mode(self, mode):
        """Установка режима считывателя"""
        cmd = ":01JMC3" if mode == "Ручной" else ":01JS41"
        self.send_command(cmd)

    def set_polarity(self, polarity):
        """Установка полярности"""
        cmd = ":01vH9C" if polarity == "1" else ":01vLFD"
        self.send_command(cmd)

    def set_interface(self, interface):
        """Установка интерфейса"""
        cmd = ":01NLA6" if interface == "Wiegand26" else ":01NHC7"
        self.send_command(cmd)

    def copy_card_number(self):
        """Копирование номера карты в буфер обмена"""
        pyperclip.copy(self.card_entry.get())

    def paste_command(self):
        """Вставка команды из буфера обмена"""
        self.cmd_entry.delete(0, END)
        self.cmd_entry.insert(0, pyperclip.paste())

    def copy_example(self):
        """Копирование примера команды"""
        try:
            text = self.cmd_examples.get(SEL_FIRST, SEL_LAST)
            pyperclip.copy(text.split('#')[0].strip())
        except:
            messagebox.showwarning("Ошибка", "Выделите команду для копирования")

    def crc8_maxim(self, data):
        """Вычисление CRC8 Maxim"""
        crc = 0
        for byte in data.encode('ascii'):
            crc = self.crc_table[crc ^ byte]
        return crc

    def send_command(self, command):
        """Отправка команды через COM-порт"""
        if not self.serial_port or not self.serial_port.is_open:
            self.log_message("Ошибка: COM-порт не открыт")
            return False

        try:
            crc = self.crc8_maxim(command)
            full_command = f"{command}{crc:02X}\r"
            self.serial_port.write(full_command.encode('ascii'))
            self.log_message(f"Отправка: {full_command.strip()}")
            return True
        except Exception as e:
            self.log_message(f"Ошибка отправки: {str(e)}")
            return False

    def send_relay_command(self, relay_num, state):
        """Отправка команды управления реле"""
        command = f":01R0{relay_num}{'H' if state else 'L'}"
        if self.send_command(command):
            self.relay_states[relay_num-1] = state
            self.update_status_indicators()

    def send_key_command(self, key_num, state):
        """Отправка команды управления ключом"""
        command = f":01K0{key_num}{'H' if state else 'L'}"
        if self.send_command(command):
            self.key_states[key_num-1] = state
            self.update_status_indicators()

    def set_polling_period(self):
        """Установка периода опроса датчиков"""
        period = self.period_entry.get()
        if period.isdigit():
            self.send_command(f":01t{int(period):02X}")

    def send_manual_command(self):
        """Отправка команды вручную"""
        cmd = self.cmd_entry.get()
        if cmd:
            self.send_command(cmd)

    def all_relays_on(self):
        """Включение всех реле"""
        for i in range(1, 7):
            self.send_relay_command(i, True)

    def all_relays_off(self):
        """Выключение всех реле"""
        for i in range(1, 7):
            self.send_relay_command(i, False)

    def connect_serial(self):
        """Подключение/отключение COM-порта"""
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
            self.connect_button.config(text="Подключиться")
            self.log_message("COM-порт отключен")
            return

        port = self.port_combobox.get()
        baudrate = int(self.baud_combobox.get())

        try:
            self.serial_port = serial.Serial(port, baudrate, timeout=1)
            self.connect_button.config(text="Отключиться")
            self.log_message(f"Подключено к {port} на {baudrate} бод")
            
            # Запуск потока для чтения ответов
            threading.Thread(target=self.read_response_loop, daemon=True).start()
        except Exception as e:
            self.log_message(f"Ошибка подключения: {str(e)}")

    def log_message(self, message):
        """Добавление сообщения в лог"""
        self.log_text.config(state=NORMAL)
        self.log_text.insert(END, message + "\n")
        self.log_text.see(END)
        self.log_text.config(state=DISABLED)

    def read_response_loop(self):
        """Цикл чтения ответов с COM-порта"""
        while self.serial_port and self.serial_port.is_open:
            try:
                if self.serial_port.in_waiting > 0:
                    response = self.serial_port.readline().decode('ascii').strip()
                    self.log_message(f"Ответ: {response}")
                    self.process_response(response)
            except Exception as e:
                self.log_message(f"Ошибка чтения: {str(e)}")
                break
            time.sleep(0.1)

    def process_response(self, response):
        """Обработка ответа от устройства"""
        if response.startswith(":01M"):
            # Ответ на запрос состояния реле и ключей
            try:
                relay_byte = int(response[4:6], 16)
                key_byte = int(response[6:8], 16)
                
                for i in range(6):
                    self.relay_states[i] = bool((relay_byte >> i) & 1)
                
                for i in range(4):
                    self.key_states[i] = bool((key_byte >> i) & 1)
                
                self.update_status_indicators()
            except:
                pass
        
        elif response.startswith(":01s"):
            # Ответ на запрос состояния датчиков
            try:
                sensor_byte = int(response[3:5], 16)
                for i in range(6):
                    self.sensor_states[i] = bool((sensor_byte >> i) & 1)
                self.update_status_indicators()
            except:
                pass
        
        elif response.startswith(":01W"):
            # Ответ от считывателя
            if len(response) > 4:
                self.card_entry.config(state='normal')
                self.card_entry.delete(0, END)
                self.card_entry.insert(0, response[4:])
                self.card_entry.config(state='readonly')


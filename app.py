# app.py
import os
import json
import uuid
from datetime import datetime
from pathlib import Path
import re
import logging
from logging.handlers import RotatingFileHandler
import atexit

from flask import Flask, render_template, request, redirect, url_for, jsonify, make_response, abort, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, BooleanField, PasswordField, IntegerField, SelectField, FloatField
from wtforms.validators import DataRequired, Email, EqualTo, NumberRange, Optional, IPAddress
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import text
import serial
from serial.tools import list_ports
import pdfkit

try:
    import cv2
    import numpy as np
    OPENCV_AVAILABLE = True
except Exception:
    cv2 = None
    np = None
    OPENCV_AVAILABLE = False

# Инициализация приложения
app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///weight.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'your-secret-key-here'

# Логирование
logs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs')
os.makedirs(logs_dir, exist_ok=True)
log_path = os.path.join(logs_dir, 'app.log')

file_handler = RotatingFileHandler(log_path, maxBytes=5 * 1024 * 1024, backupCount=5, encoding='utf-8')
file_handler.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(name)s: %(message)s')
file_handler.setFormatter(formatter)

app.logger.setLevel(logging.INFO)
app.logger.addHandler(file_handler)
logging.getLogger().setLevel(logging.INFO)
logging.getLogger().addHandler(file_handler)

# Настройка PDFKit
try:
    wkhtmltopdf_path = r'C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe'
    config = pdfkit.configuration(wkhtmltopdf=wkhtmltopdf_path)
    PDFKIT_AVAILABLE = True
except:
    config = None
    PDFKIT_AVAILABLE = False

# Инициализация расширений
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# Модели базы данных
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class WeightTerminalSettings(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    enabled = db.Column(db.Boolean, default=False)
    com_port = db.Column(db.String(50))
    use_socket = db.Column(db.Boolean, default=False)
    socket_ip = db.Column(db.String(50))
    socket_port = db.Column(db.Integer)
    use_modbus = db.Column(db.Boolean, default=False)
    modbus_ip = db.Column(db.String(50))
    modbus_port = db.Column(db.Integer)
    terminal_model = db.Column(db.String(100))
    weight_multiplier = db.Column(db.Float, default=1.0)
    zero_offset = db.Column(db.Float, default=0.0)
    network_address = db.Column(db.Integer, default=1)
    baud_rate = db.Column(db.Integer, default=9600)
    parity = db.Column(db.String(10), default='None')
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    user = db.relationship('User', backref=db.backref('terminal_settings', lazy=True))
    use_raw_value = db.Column(db.Boolean, default=False)  # Новое поле

class WeightRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    record_type = db.Column(db.String(10), nullable=False)  # 'brutto' или 'tara'
    vehicle_number = db.Column(db.String(20), nullable=False)
    driver_name = db.Column(db.String(100), nullable=False)
    weight = db.Column(db.Float, nullable=False)
    cargo_name = db.Column(db.String(100), nullable=False)
    warehouse = db.Column(db.String(100))
    trailer_number = db.Column(db.String(20))
    operation_time = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    user = db.relationship('User', backref=db.backref('records', lazy=True))

class ReportTemplate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    template_html = db.Column(db.Text, nullable=False)
    default = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    user = db.relationship('User', backref=db.backref('templates', lazy=True))

class ReferenceCategory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    description = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ReferenceItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    value = db.Column(db.String(200), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('reference_category.id'), nullable=False)
    category = db.relationship('ReferenceCategory', backref=db.backref('items', lazy=True))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class CameraConfig(db.Model):
    """Конфигурация IP-камер (до 6 штук на пользователя)"""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    index = db.Column(db.Integer, nullable=False)  # 0-5

    active = db.Column(db.Boolean, default=False)
    name = db.Column(db.String(100))
    rtsp_url = db.Column(db.String(500))
    delay_ms = db.Column(db.Integer, default=0)
    # display_mode: 'rtsp' или 'http' — какой тип потока использовать в интерфейсе
    display_mode = db.Column(db.String(10), default='rtsp')
    # HTTP-настройки (для удобной сборки URL и интеграции с камерами)
    http_ip = db.Column(db.String(100))
    http_port = db.Column(db.Integer)
    http_username = db.Column(db.String(100))
    http_password = db.Column(db.String(100))
    # all = все взвешивания, audit = только аудит, none = не снимать автоматически
    event_priority = db.Column(db.String(20), default='all')

    user = db.relationship('User', backref=db.backref('camera_configs', lazy=True))


class CameraSnapshot(db.Model):
    """Снимки с камер, привязанные к событиям"""
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, nullable=False)  # WeightRecord.id или id события аудита
    event_type = db.Column(db.String(20), nullable=False)  # 'weighing' или 'audit'
    camera_name = db.Column(db.String(100))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    file_path = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class KPOSettings(db.Model):
    """Настройки контроллера периферийных операций (КПО)"""
    id = db.Column(db.Integer, primary_key=True)
    enabled = db.Column(db.Boolean, default=False)
    com_port = db.Column(db.String(50))
    baud_rate = db.Column(db.Integer, default=9600)
    
    # Логика срабатывания контроллера
    trigger_on_platform_entry = db.Column(db.Boolean, default=False)  # После заезда на платформу
    trigger_on_weight_save = db.Column(db.Boolean, default=True)  # После сохранения взвешивания
    trigger_on_brutto = db.Column(db.Boolean, default=True)  # При сохранении брутто
    trigger_on_tara = db.Column(db.Boolean, default=True)  # При сохранении тары
    
    # Действия контроллера
    action_relay_on_entry = db.Column(db.String(100))  # Какие реле включить при заезде (например, "1,2,3")
    action_relay_on_save = db.Column(db.String(100))  # Какие реле включить при сохранении
    action_relay_on_brutto = db.Column(db.String(100))  # Какие реле включить при брутто
    action_relay_on_tara = db.Column(db.String(100))  # Какие реле включить при таре
    
    # Датчики позиционирования
    sensor_for_entry_detection = db.Column(db.String(10))  # Номер датчика для определения заезда (например, "S1")
    
    # Светофоры (через реле)
    traffic_light_red_relay = db.Column(db.Integer)  # Реле для красного света
    traffic_light_yellow_relay = db.Column(db.Integer)  # Реле для желтого света
    traffic_light_green_relay = db.Column(db.Integer)  # Реле для зеленого света
    
    # Шлагбаум (через реле)
    barrier_open_relay = db.Column(db.Integer)  # Реле для открытия шлагбаума
    barrier_close_relay = db.Column(db.Integer)  # Реле для закрытия шлагбаума
    
    # Задержки (в секундах)
    relay_delay_after_entry = db.Column(db.Integer, default=0)  # Задержка после заезда
    relay_delay_after_save = db.Column(db.Integer, default=0)  # Задержка после сохранения
    
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    user = db.relationship('User', backref=db.backref('kpo_settings', lazy=True))

# Формы
class LoginForm(FlaskForm):
    username = StringField('Имя пользователя', validators=[DataRequired()])
    password = PasswordField('Пароль', validators=[DataRequired()])

class RegistrationForm(FlaskForm):
    username = StringField('Имя пользователя', validators=[DataRequired()])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Пароль', validators=[DataRequired()])
    confirm_password = PasswordField('Подтвердите пароль', 
                                   validators=[DataRequired(), EqualTo('password')])

class TerminalSettingsForm(FlaskForm):
    enabled = BooleanField('Включить терминал')
    com_port = SelectField('COM-порт', choices=[])
    use_socket = BooleanField('Использовать Сокет')
    socket_ip = StringField('IP сокета', validators=[Optional(), IPAddress()])
    socket_port = IntegerField('Порт сокета', validators=[Optional(), NumberRange(min=1, max=65535)])
    use_modbus = BooleanField('Использовать ModbusTCP')
    modbus_ip = StringField('IP Modbus', validators=[Optional(), IPAddress()])
    modbus_port = IntegerField('Порт Modbus', validators=[Optional(), NumberRange(min=1, max=65535)])
    terminal_model = SelectField('Модель терминала', choices=[
        ('', '-- Выберите модель --'),
        ('CAS', 'CAS'),
        ('Dini Argeo', 'Dini Argeo'),
        ('Mettler Toledo', 'Mettler Toledo'),
        ('Avery Weigh-Tronix', 'Avery Weigh-Tronix'),
        ('Sartorius', 'Sartorius')
    ], validators=[Optional()])
    weight_multiplier = FloatField('Множитель веса', default=1.0, validators=[NumberRange(min=0.0001)])
    zero_offset = FloatField('Условный ноль (тонны)', default=0.0)
    network_address = IntegerField('Сетевой адрес', default=1, validators=[NumberRange(min=0)])
    baud_rate = SelectField('Скорость', choices=[
        (9600, '9600'),
        (19200, '19200'),
        (38400, '38400'),
        (57600, '57600'),
        (115200, '115200')
    ], default=9600)
    parity = SelectField('Чётность', choices=[
        ('None', 'Нет'),
        ('Even', 'Чёт'),
        ('Odd', 'Нечёт')
    ], default='None')
    use_raw_value = BooleanField('Использовать сырое значение с порта')  # Новое поле

class TemplateForm(FlaskForm):
    name = StringField('Название', validators=[DataRequired()])
    template_html = TextAreaField('HTML шаблон', validators=[DataRequired()])
    default = BooleanField('По умолчанию')

class SettingsForm(FlaskForm):
    company_name = StringField('Название организации')
    decimal_places = IntegerField('Знаков после запятой', validators=[NumberRange(min=1, max=4)])

class ReferenceItemForm(FlaskForm):
    value = StringField('Значение', validators=[DataRequired()])


class VideoSettingsForm(FlaskForm):
    """Форма настроек видео (используем для CSRF, сами поля обрабатываем вручную)"""
    pass


class KPOSettingsForm(FlaskForm):
    enabled = BooleanField('Включить контроллер KPO')
    com_port = SelectField('COM-порт', choices=[], validators=[Optional()])
    baud_rate = SelectField('Скорость', choices=[
        (9600, '9600'),
        (19200, '19200'),
        (38400, '38400'),
        (57600, '57600'),
        (115200, '115200')
    ], default=9600)
    
    # Логика срабатывания
    trigger_on_platform_entry = BooleanField('Срабатывать при заезде на платформу')
    trigger_on_weight_save = BooleanField('Срабатывать при сохранении взвешивания')
    trigger_on_brutto = BooleanField('Срабатывать при сохранении брутто')
    trigger_on_tara = BooleanField('Срабатывать при сохранении тары')
    
    # Действия реле
    action_relay_on_entry = StringField('Реле при заезде (номера через запятую, например: 1,2,3)', validators=[Optional()])
    action_relay_on_save = StringField('Реле при сохранении (номера через запятую)', validators=[Optional()])
    action_relay_on_brutto = StringField('Реле при брутто (номера через запятую)', validators=[Optional()])
    action_relay_on_tara = StringField('Реле при таре (номера через запятую)', validators=[Optional()])
    
    # Датчики
    sensor_for_entry_detection = SelectField('Датчик для определения заезда', choices=[
        ('', '-- Не использовать --'),
        ('S1', 'S1'),
        ('S2', 'S2'),
        ('S3', 'S3'),
        ('S4', 'S4'),
        ('S5', 'S5'),
        ('S6', 'S6')
    ], validators=[Optional()])
    
    # Светофоры
    traffic_light_red_relay = IntegerField('Реле красного света (1-6)', validators=[Optional(), NumberRange(min=1, max=6)])
    traffic_light_yellow_relay = IntegerField('Реле желтого света (1-6)', validators=[Optional(), NumberRange(min=1, max=6)])
    traffic_light_green_relay = IntegerField('Реле зеленого света (1-6)', validators=[Optional(), NumberRange(min=1, max=6)])
    
    # Шлагбаум
    barrier_open_relay = IntegerField('Реле открытия шлагбаума (1-6)', validators=[Optional(), NumberRange(min=1, max=6)])
    barrier_close_relay = IntegerField('Реле закрытия шлагбаума (1-6)', validators=[Optional(), NumberRange(min=1, max=6)])
    
    # Задержки
    relay_delay_after_entry = IntegerField('Задержка после заезда (сек)', default=0, validators=[Optional(), NumberRange(min=0)])
    relay_delay_after_save = IntegerField('Задержка после сохранения (сек)', default=0, validators=[Optional(), NumberRange(min=0)])

# Утилиты
class AppSettings:
    def __init__(self, file_path='app_settings.json'):
        self.file_path = file_path
        self.settings = self.load_settings()
    
    def load_settings(self):
        if os.path.exists(self.file_path):
            with open(self.file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}
    
    def save_settings(self):
        with open(self.file_path, 'w', encoding='utf-8') as f:
            json.dump(self.settings, f, ensure_ascii=False, indent=2)
    
    def get(self, key, default=None):
        keys = key.split('.')
        value = self.settings
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        return value.get('value', default) if isinstance(value, dict) else value
    
    def set(self, key, value):
        keys = key.split('.')
        current = self.settings
        for k in keys[:-1]:
            if k not in current:
                current[k] = {}
            current = current[k]
        current[keys[-1]] = {'value': value}
        self.save_settings()

def get_available_com_ports():
    """Получаем список доступных COM-портов"""
    ports = serial.tools.list_ports.comports()
    return [(port.device, port.device) for port in ports]


def _open_rtsp_and_grab_frame(rtsp_url):
    """Открытие RTSP и захват одного кадра (для снимков)"""
    if not OPENCV_AVAILABLE:
        app.logger.warning("Попытка захвата кадра без установленного OpenCV")
        return None

    cap = cv2.VideoCapture(rtsp_url)
    if not cap.isOpened():
        return None
    ok, frame = cap.read()
    cap.release()
    if not ok or frame is None:
        return None
    return frame


def capture_snapshots_for_event(event_type: str, event_id: int, user_id: int):
    """
    Захват снимков со всех активных камер для события.

    event_type: 'weighing' или 'audit'
    """
    if not OPENCV_AVAILABLE:
        app.logger.info("Снимки не делаются: OpenCV недоступен")
        return

    # Подбираем камеры по приоритету
    configs = CameraConfig.query.filter_by(user_id=user_id, active=True).all()
    if not configs:
        return

    base_dir = os.path.join('static', 'snapshots')
    os.makedirs(base_dir, exist_ok=True)

    for cfg in configs:
        # Фильтрация по приоритету события
        if cfg.event_priority == 'none':
            continue
        if event_type == 'weighing' and cfg.event_priority not in ('all', 'weighing'):
            continue
        if event_type == 'audit' and cfg.event_priority not in ('all', 'audit'):
            continue

        if not cfg.rtsp_url:
            continue

        frame = _open_rtsp_and_grab_frame(cfg.rtsp_url)
        if frame is None:
            app.logger.warning(f"Не удалось получить кадр с камеры '{cfg.name}' ({cfg.rtsp_url})")
            continue

        # Кодируем в JPEG
        ok, buffer = cv2.imencode('.jpg', frame)
        if not ok:
            app.logger.warning(f"Не удалось кодировать кадр в JPEG для камеры '{cfg.name}'")
            continue

        # Имя файла
        ts = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
        filename = f"{event_type}_{event_id}_cam{cfg.index + 1}_{ts}.jpg"
        file_path = os.path.join(base_dir, filename)

        with open(file_path, 'wb') as f:
            f.write(buffer.tobytes())

        snapshot = CameraSnapshot(
            event_id=event_id,
            event_type=event_type,
            camera_name=cfg.name or f'Камера {cfg.index + 1}',
            file_path=file_path.replace('\\', '/')
        )
        db.session.add(snapshot)

    db.session.commit()

def init_db():
    with app.app_context():
        if not os.path.exists('instance'):
            os.makedirs('instance')
        # Папка для снимков с камер
        snapshots_dir = os.path.join('static', 'snapshots')
        os.makedirs(snapshots_dir, exist_ok=True)
        db.create_all()

        # Простейшая миграция таблицы camera_config под новые HTTP-поля
        try:
            result = db.session.execute(text("PRAGMA table_info('camera_config')"))
            existing_cols = {row[1] for row in result}
            alter_statements = []
            if 'http_ip' not in existing_cols:
                alter_statements.append("ALTER TABLE camera_config ADD COLUMN http_ip TEXT")
            if 'http_port' not in existing_cols:
                alter_statements.append("ALTER TABLE camera_config ADD COLUMN http_port INTEGER")
            if 'http_username' not in existing_cols:
                alter_statements.append("ALTER TABLE camera_config ADD COLUMN http_username TEXT")
            if 'http_password' not in existing_cols:
                alter_statements.append("ALTER TABLE camera_config ADD COLUMN http_password TEXT")
            if 'display_mode' not in existing_cols:
                alter_statements.append("ALTER TABLE camera_config ADD COLUMN display_mode TEXT DEFAULT 'rtsp'")

            for stmt in alter_statements:
                db.session.execute(text(stmt))
            if alter_statements:
                db.session.commit()
                app.logger.info("CameraConfig table migrated with new HTTP/RTSP columns")
        except Exception as e:
            app.logger.exception(f"CameraConfig migration failed: {e}")
        
        # Создаем первого пользователя
        if not User.query.first():
            admin = User(
                username='admin',
                email='admin@example.com',
                is_active=True
            )
            admin.set_password('admin')
            db.session.add(admin)
            db.session.commit()
        
        # Создаем справочники
        categories = [
            ('cargo_name', 'Наименования грузов'),
            ('warehouse', 'Склады'),
            ('driver_name', 'ФИО водителей'),
            ('vehicle_number', 'Номера транспортных средств')
        ]
        
        for name, desc in categories:
            if not ReferenceCategory.query.filter_by(name=name).first():
                category = ReferenceCategory(name=name, description=desc)
                db.session.add(category)
        
        # Создаем шаблон по умолчанию
        if not ReportTemplate.query.first():
            default_template = ReportTemplate(
                name="Стандартный шаблон",
                template_html="""
                <!DOCTYPE html>
                <html>
                <head>
                    <meta charset="UTF-8">
                    <title>Отчет по взвешиваниям</title>
                    <style>
                        body { font-family: Arial, sans-serif; margin: 20px; }
                        table { width: 100%; border-collapse: collapse; margin-top: 20px; }
                        th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
                        th { background-color: #f2f2f2; }
                        .header { text-align: center; margin-bottom: 30px; }
                    </style>
                </head>
                <body>
                    <div class="header">
                        <h1>Отчет по взвешиваниям</h1>
                        <p>Период: {{ start_date }} - {{ end_date }}</p>
                    </div>
                    <table>
                        <thead>
                            <tr>
                                <th>Дата</th>
                                <th>Тип</th>
                                <th>ТС</th>
                                <th>Груз</th>
                                <th>Вес (кг)</th>
                                <th>Склад</th>
                            </tr>
                        </thead>
                        <tbody>
                            {% for record in records %}
                            <tr>
                                <td>{{ record.operation_time.strftime('%d.%m.%Y %H:%M') }}</td>
                                <td>{{ 'Брутто' if record.record_type == 'brutto' else 'Тара' }}</td>
                                <td>{{ record.vehicle_number }}</td>
                                <td>{{ record.cargo_name }}</td>
                                <td>{{ "%.1f"|format(record.weight) }}</td>
                                <td>{{ record.warehouse or '-' }}</td>
                            </tr>
                            {% endfor %}
                        </tbody>
                    </table>
                </body>
                </html>
                """,
                default=True,
                user_id=1
            )
            db.session.add(default_template)
        
        db.session.commit()

# Обработчики Flask-Login
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Роуты
@app.route('/')
@login_required
def index():
    records = WeightRecord.query.filter_by(user_id=current_user.id).order_by(WeightRecord.operation_time.desc()).limit(10).all()
    camera_configs = CameraConfig.query.filter_by(user_id=current_user.id).order_by(CameraConfig.index).all()
    templates = ReportTemplate.query.filter_by(user_id=current_user.id).all()
    return render_template('index.html', records=records, templates=templates, cameras=camera_configs)

# Авторизация
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data):
            login_user(user)
            app.logger.info(f"USER_LOGIN username={user.username} ip={request.remote_addr}")
            return redirect(url_for('index'))
        app.logger.warning(f"USER_LOGIN_FAILED username={form.username.data} ip={request.remote_addr}")
        flash('Неверное имя пользователя или пароль', 'danger')
    
    return render_template('auth/login.html', form=form)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    form = RegistrationForm()
    if form.validate_on_submit():
        if User.query.filter_by(username=form.username.data).first():
            flash('Пользователь с таким именем уже существует', 'danger')
            return render_template('auth/register.html', form=form)
        
        if User.query.filter_by(email=form.email.data).first():
            flash('Пользователь с таким email уже существует', 'danger')
            return render_template('auth/register.html', form=form)
        
        user = User(username=form.username.data, email=form.email.data)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        
        flash('Регистрация успешна! Теперь вы можете войти.', 'success')
        return redirect(url_for('login'))
    
    return render_template('auth/register.html', form=form)

@app.route('/logout')
@login_required
def logout():
    if current_user.is_authenticated:
        app.logger.info(f"USER_LOGOUT username={current_user.username} ip={request.remote_addr}")
    logout_user()
    return redirect(url_for('login'))

# Весовые записи
def get_raw_weight_from_port(settings):
    try:
        port = settings.com_port
        baudrate = settings.baud_rate or 9600
        print(f"Пробую открыть порт {port} со скоростью {baudrate}")
        with serial.Serial(port, baudrate, timeout=1) as ser:
            line = ser.readline().decode(errors='ignore').strip()
            print(f"С порта {port} пришло: {line}")  # Для отладки
            if line:
                # Ищем все числа формата 000.000 в строке
                numbers = re.findall(r'\d{3}\.\d{3}', line)
                if numbers:
                    last_value = numbers[-1]
                    try:
                        value = float(last_value)
                        return value
                    except Exception as e:
                        print(f"Ошибка преобразования строки в число: {e}")
                        return None
                else:
                    print("В строке не найдено ни одного числа формата 000.000")
                    return None
            else:
                print("С порта пришла пустая строка")
                return None
    except Exception as e:
        print(f"Ошибка при чтении с порта: {e}")
        return None

@app.route('/get_current_weight')
@login_required
def get_current_weight():
    try:
        settings = WeightTerminalSettings.query.filter_by(user_id=current_user.id).first()
        if not settings or not settings.enabled:
            return jsonify({'weight': None})
        if settings.use_raw_value:
            weight = get_raw_weight_from_port(settings)
        else:
            weight = 1234.56 * settings.weight_multiplier - settings.zero_offset
        if weight is None:
            return jsonify({'weight': None})
        return jsonify({'weight': round(weight, 2)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/add_weight_record', methods=['POST'])
@login_required
def add_weight_record():
    try:
        settings = WeightTerminalSettings.query.filter_by(user_id=current_user.id).first()
        
        # Безопасное получение веса из формы
        weight_str = request.form.get('weight')
        if not weight_str or weight_str == '---':
            flash('Вес не указан', 'danger')
            return redirect(url_for('index'))
        
        try:
            weight = float(weight_str)
        except ValueError:
            flash('Неверный формат веса', 'danger')
            return redirect(url_for('index'))
        
        # Получаем остальные данные из формы с проверкой
        required_fields = ['record_type', 'vehicle_number', 'driver_name', 'cargo_name']
        for field in required_fields:
            if not request.form.get(field):
                flash(f'Поле "{field}" обязательно для заполнения', 'danger')
                return redirect(url_for('index'))
        
        # Создаем запись
        record = WeightRecord(
            record_type=request.form['record_type'],
            vehicle_number=request.form['vehicle_number'],
            driver_name=request.form['driver_name'],
            weight=weight,
            cargo_name=request.form['cargo_name'],
            warehouse=request.form.get('warehouse', ''),
            trailer_number=request.form.get('trailer_number', ''),
            user_id=current_user.id
        )
        
        db.session.add(record)
        db.session.commit()

        # Интеграция с KPO контроллером
        try:
            from modules.kpo.kpo_integration import KPOIntegration
            kpo_settings = KPOSettings.query.filter_by(user_id=current_user.id).first()
            if kpo_settings and kpo_settings.enabled:
                kpo = KPOIntegration(kpo_settings)
                if kpo.connect():
                    kpo.on_weight_saved(record.record_type)
                    kpo.disconnect()
        except Exception as e:
            app.logger.error(f"Ошибка интеграции KPO: {e}")
            # Не прерываем процесс сохранения, если KPO не работает

        # Захват снимков с камер
        try:
            capture_snapshots_for_event(
                event_type='weighing', 
                event_id=record.id, 
                user_id=current_user.id
            )
        except Exception as e:
            app.logger.error(f"Ошибка захвата снимков: {e}")

        flash('Запись добавлена успешно', 'success')
        return redirect(url_for('index'))
        
    except Exception as e:
        app.logger.exception(f"Ошибка при сохранении записи: {e}")
        flash(f'Ошибка при сохранении записи: {str(e)}', 'danger')
        return redirect(url_for('index'))

@app.route('/edit_record/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_record(id):
    record = WeightRecord.query.get_or_404(id)
    if record.user_id != current_user.id:
        abort(403)
    
    if request.method == 'POST':
        record.record_type = request.form['record_type']
        record.vehicle_number = request.form['vehicle_number']
        record.driver_name = request.form['driver_name']
        record.weight = float(request.form['weight'])
        record.cargo_name = request.form['cargo_name']
        record.warehouse = request.form.get('warehouse')
        record.trailer_number = request.form.get('trailer_number')
        db.session.commit()
        flash('Запись обновлена успешно', 'success')
        return redirect(url_for('index'))
    
    return render_template('edit_record.html', record=record)

@app.route('/delete_record/<int:id>', methods=['POST'])
@login_required
def delete_record(id):
    record = WeightRecord.query.get_or_404(id)
    if record.user_id != current_user.id:
        abort(403)
    
    db.session.delete(record)
    db.session.commit()
    flash('Запись удалена успешно', 'success')
    return redirect(url_for('index'))

# Настройки терминала
@app.route('/terminal_settings', methods=['GET', 'POST'])
@login_required
def terminal_settings():
    settings = WeightTerminalSettings.query.filter_by(user_id=current_user.id).first()
    if not settings:
        settings = WeightTerminalSettings(user_id=current_user.id)
        db.session.add(settings)
        db.session.commit()

    form = TerminalSettingsForm(obj=settings)
    form.com_port.choices = get_available_com_ports()
    
    if form.validate_on_submit():
        form.populate_obj(settings)
        db.session.commit()
        flash('Настройки терминала сохранены', 'success')
        return redirect(url_for('terminal_settings'))
    
    return render_template('reference/terminal_settings.html', 
                         form=form, 
                         current_weight=get_current_weight())


# Настройки видео (IP-камер)
@app.route('/video_settings', methods=['GET', 'POST'])
@login_required
def video_settings():
    form = VideoSettingsForm()

    # Загружаем текущие конфиги (до 6 камер по индексам 0-5)
    existing = {
        cfg.index: cfg
        for cfg in CameraConfig.query.filter_by(user_id=current_user.id).all()
    }

    if request.method == 'POST' and form.validate_on_submit():
        for i in range(6):
            prefix = f'cam_{i}_'
            active = request.form.get(prefix + 'active') == 'on'
            name = request.form.get(prefix + 'name', '').strip()
            rtsp_url = request.form.get(prefix + 'rtsp_url', '').strip()
            delay_ms = request.form.get(prefix + 'delay_ms') or '0'
            priority = request.form.get(prefix + 'event_priority', 'all')
            display_mode = request.form.get(prefix + 'display_mode', 'rtsp')
            http_ip = request.form.get(prefix + 'http_ip', '').strip()
            http_port = request.form.get(prefix + 'http_port') or None
            http_username = request.form.get(prefix + 'http_username', '').strip()
            http_password = request.form.get(prefix + 'http_password', '').strip()

            try:
                delay_ms_int = int(delay_ms)
            except ValueError:
                delay_ms_int = 0

            try:
                http_port_int = int(http_port) if http_port else None
            except ValueError:
                http_port_int = None

            cfg = existing.get(i)
            if not cfg:
                cfg = CameraConfig(user_id=current_user.id, index=i)
                db.session.add(cfg)

            cfg.active = active
            cfg.name = name or f'Камера {i + 1}'
            cfg.rtsp_url = rtsp_url
            cfg.delay_ms = delay_ms_int
            cfg.event_priority = priority
            cfg.display_mode = display_mode if display_mode in ('rtsp', 'http') else 'rtsp'
            cfg.http_ip = http_ip or None
            cfg.http_port = http_port_int
            cfg.http_username = http_username or None
            cfg.http_password = http_password or None

        db.session.commit()
        flash('Настройки видео сохранены', 'success')
        return redirect(url_for('video_settings'))

    # Формируем список камер для отображения в таблице
    cameras = []
    for i in range(6):
        cfg = existing.get(i)
        cameras.append({
            'index': i,
            'active': cfg.active if cfg else False,
            'name': cfg.name if cfg else f'Камера {i + 1}',
            'rtsp_url': cfg.rtsp_url if cfg else '',
            'delay_ms': cfg.delay_ms if cfg else 0,
            'event_priority': cfg.event_priority if cfg else 'all',
            'display_mode': cfg.display_mode if cfg else 'rtsp',
            'http_ip': cfg.http_ip if cfg else '',
            'http_port': cfg.http_port if cfg and cfg.http_port is not None else '',
            'http_username': cfg.http_username if cfg else '',
            'http_password': cfg.http_password if cfg else '',
        })

    return render_template('settings_video.html', form=form, cameras=cameras)

# Настройки KPO контроллера
@app.route('/kpo_settings', methods=['GET', 'POST'])
@login_required
def kpo_settings():
    settings = KPOSettings.query.filter_by(user_id=current_user.id).first()
    if not settings:
        settings = KPOSettings(user_id=current_user.id)
        db.session.add(settings)
        db.session.commit()

    form = KPOSettingsForm(obj=settings)
    form.com_port.choices = get_available_com_ports()
    
    if form.validate_on_submit():
        form.populate_obj(settings)
        db.session.commit()
        flash('Настройки KPO контроллера сохранены', 'success')
        return redirect(url_for('kpo_settings'))
    
    return render_template('reference/kpo_settings.html', form=form)

# Настройки приложения
@app.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    form = SettingsForm()
    settings = AppSettings()
    
    if form.validate_on_submit():
        settings.set('application.company_name', form.company_name.data)
        settings.set('application.decimal_places', form.decimal_places.data)
        flash('Настройки сохранены', 'success')
        return redirect(url_for('settings'))
    
    form.company_name.data = settings.get('application.company_name', '')
    form.decimal_places.data = settings.get('application.decimal_places', 2)
    
    return render_template('settings.html', form=form)

# Справочники
@app.route('/manage_reference/<category_name>')
@login_required
def manage_reference(category_name):
    category = ReferenceCategory.query.filter_by(name=category_name).first_or_404()
    items = ReferenceItem.query.filter_by(category_id=category.id).order_by(ReferenceItem.value).all()
    return render_template('reference/manage.html', category=category, items=items)

@app.route('/reference/<category_name>/add', methods=['POST'])
@login_required
def add_reference_item(category_name):
    category = ReferenceCategory.query.filter_by(name=category_name).first_or_404()
    value = request.form.get('value', '').strip()
    
    if value:
        existing = ReferenceItem.query.filter_by(category_id=category.id, value=value).first()
        if not existing:
            item = ReferenceItem(value=value, category_id=category.id)
            db.session.add(item)
            db.session.commit()
            flash('Элемент добавлен успешно', 'success')
        else:
            flash('Такой элемент уже существует', 'warning')
    else:
        flash('Значение не может быть пустым', 'danger')
    
    return redirect(url_for('manage_reference', category_name=category_name))

@app.route('/reference/<category_name>/delete/<int:id>', methods=['POST'])
@login_required
def delete_reference_item(category_name, id):
    item = ReferenceItem.query.get_or_404(id)
    db.session.delete(item)
    db.session.commit()
    flash('Элемент удален успешно', 'success')
    return redirect(url_for('manage_reference', category_name=category_name))

@app.route('/api/reference/<category_name>/search')
@login_required
def search_reference(category_name):
    category = ReferenceCategory.query.filter_by(name=category_name).first_or_404()
    query = request.args.get('q', '').strip()
    
    if len(query) < 2:
        return jsonify([])
    
    items = ReferenceItem.query.filter(
        ReferenceItem.category_id == category.id,
        ReferenceItem.value.ilike(f'%{query}%')
    ).limit(10).all()
    
    return jsonify([item.value for item in items])

# Шаблоны отчетов
@app.route('/list_templates')
@login_required
def list_templates():
    templates = ReportTemplate.query.filter_by(user_id=current_user.id).all()
    return render_template('templates/list.html', templates=templates)

@app.route('/edit_template/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_template(id):
    if id == 0:
        template = None
    else:
        template = ReportTemplate.query.get_or_404(id)
        if template.user_id != current_user.id:
            abort(403)
    
    form = TemplateForm()
    if form.validate_on_submit():
        if template is None:
            template = ReportTemplate(
                name=form.name.data,
                template_html=form.template_html.data,
                default=form.default.data,
                user_id=current_user.id
            )
            db.session.add(template)
        else:
            template.name = form.name.data
            template.template_html = form.template_html.data
            template.default = form.default.data
        
        if form.default.data:
            ReportTemplate.query.filter_by(user_id=current_user.id).update({'default': False})
        
        db.session.commit()
        flash('Шаблон сохранен успешно', 'success')
        return redirect(url_for('list_templates'))
    
    if template:
        form.name.data = template.name
        form.template_html.data = template.template_html
        form.default.data = template.default
    
    return render_template('templates/edit.html', form=form, template=template)

@app.route('/generate_report')
@login_required
def generate_report():
    template_id = request.args.get('template_id', type=int)
    template = ReportTemplate.query.get_or_404(template_id)
    
    if template.user_id != current_user.id:
        abort(403)
    
    from datetime import timedelta
    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=30)
    
    records = WeightRecord.query.filter(
        WeightRecord.user_id == current_user.id,
        WeightRecord.operation_time >= start_date,
        WeightRecord.operation_time <= end_date
    ).order_by(WeightRecord.operation_time.desc()).all()
    
    html_content = render_template_string(
        template.template_html,
        records=records,
        start_date=start_date.strftime('%d.%m.%Y'),
        end_date=end_date.strftime('%d.%m.%Y')
    )
    
    if PDFKIT_AVAILABLE:
        try:
            pdf = pdfkit.from_string(html_content, False, configuration=config)
            
            response = make_response(pdf)
            response.headers['Content-Type'] = 'application/pdf'
            response.headers['Content-Disposition'] = f'attachment; filename=report_{datetime.now().strftime("%Y%m%d_%H%M%S")}.pdf'
            return response
        except Exception as e:
            flash(f'Ошибка при генерации PDF: {str(e)}', 'danger')
            return redirect(url_for('index'))
    else:
        response = make_response(html_content)
        response.headers['Content-Type'] = 'text/html'
        response.headers['Content-Disposition'] = f'attachment; filename=report_{datetime.now().strftime("%Y%m%d_%H%M%S")}.html'
        return response

@app.route('/delete_template/<int:id>', methods=['POST'])
@login_required
def delete_template(id):
    template = ReportTemplate.query.get_or_404(id)
    if template.user_id != current_user.id:
        abort(403)
    
    db.session.delete(template)
    db.session.commit()
    flash('Шаблон удален успешно', 'success')
    return redirect(url_for('list_templates'))


@app.route('/record_photos/<int:id>')
@login_required
def record_photos(id):
    """Галерея снимков для конкретного взвешивания"""
    record = WeightRecord.query.get_or_404(id)
    if record.user_id != current_user.id:
        abort(403)

    photos = CameraSnapshot.query.filter_by(event_type='weighing', event_id=id).order_by(CameraSnapshot.timestamp).all()
    return render_template('record_photos.html', record=record, photos=photos)

# Вспомогательные функции
def render_template_string(template_string, **context):
    from jinja2 import Template
    template = Template(template_string)
    return template.render(**context)

def _log_app_start():
    app.logger.info("APP_START")


def _log_app_stop():
    app.logger.info("APP_STOP")


atexit.register(_log_app_stop)


# Запуск приложения
if __name__ == '__main__':
    try:
        _log_app_start()
        init_db()
        app.run(debug=True)
    except Exception as e:
        app.logger.exception(f"APP_CRASHED: {e}")
        raise
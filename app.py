from flask import Flask
from flask_login import LoginManager
from dotenv import load_dotenv
import os
from datetime import timedelta
from models import db, User, Survey, Question, Answer, RoleEnum, QuestionTypeEnum

load_dotenv()

login_manager = LoginManager()

def create_app():
    app = Flask(__name__)
    
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-key')
    app.config['SQLALCHEMY_DATABASE_URI'] = f"postgresql://{os.getenv('DB_USER')}:{os.getenv('DB_PASSWORD')}@{os.getenv('DB_HOST')}/{os.getenv('DB_NAME')}"
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    app.config['REMEMBER_COOKIE_DURATION'] = timedelta(seconds=1)
    app.config['SESSION_COOKIE_DURATION'] = timedelta(minutes=30)
    
    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = 'main.login'
    login_manager.login_message = 'Пожалуйста, авторизуйтесь'
    login_manager.login_message_category = 'warning'
    
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))
    
    # Регистрируем маршруты
    from routes import bp
    app.register_blueprint(bp)
    
    return app

def init_database(app):
    # Создание таблиц и заполнение тестовыми данными
    with app.app_context():
        try:
            db.drop_all()
            db.create_all()
            
            # Создаем администратора
            admin = User(username='admin', email='admin@example.com', role=RoleEnum.ADMIN)
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
            
            # Создаем обычного пользователя
            user = User(username='user', email='user@example.com', role=RoleEnum.USER)
            user.set_password('user123')
            db.session.add(user)
            db.session.commit()
            
            # Создаем тестовый опрос от администратора с разными типами вопросов
            test_survey = Survey(
                title='Тестовый опрос с новыми типами вопросов',
                description='Пожалуйста, ответьте на вопросы разных типов',
                author_id=admin.id
            )
            db.session.add(test_survey)
            db.session.flush()
            
            # Вопрос 1: Одиночный выбор
            q1 = Question(
                question_text='Как вы оцениваете наш сервис?',
                question_type=QuestionTypeEnum.SINGLE_CHOICE,
                survey_id=test_survey.id
            )
            q1.set_options(['Отлично', 'Хорошо', 'Удовлетворительно', 'Плохо'], has_other=True)
            db.session.add(q1)
            
            # Вопрос 2: Множественный выбор
            q2 = Question(
                question_text='Какие функции вы хотели бы видеть? (можно выбрать несколько)',
                question_type=QuestionTypeEnum.MULTIPLE_CHOICE,
                survey_id=test_survey.id
            )
            q2.set_options(['Аналитика ответов', 'Экспорт результатов', 'API интеграция', 'Мобильное приложение'], has_other=True)
            db.session.add(q2)
            
            # Вопрос 3: Текстовый ответ
            q3 = Question(
                question_text='Что можно улучшить в работе сервиса?',
                question_type=QuestionTypeEnum.TEXT,
                survey_id=test_survey.id
            )
            db.session.add(q3)
            
            db.session.commit()
            
            # Создаем второй опрос от обычного пользователя
            second_survey = Survey(
                title='Опрос о предпочтениях',
                description='Расскажите о ваших интересах и предпочтениях',
                author_id=user.id
            )
            db.session.add(second_survey)
            db.session.flush()
            
            # Вопрос 1: Одиночный выбор
            q4 = Question(
                question_text='Какое ваше любимое время года?',
                question_type=QuestionTypeEnum.SINGLE_CHOICE,
                survey_id=second_survey.id
            )
            q4.set_options(['Весна', 'Лето', 'Осень', 'Зима'])
            db.session.add(q4)
            
            # Вопрос 2: Множественный выбор
            q5 = Question(
                question_text='Какие жанры фильмов вы предпочитаете? (можно выбрать несколько)',
                question_type=QuestionTypeEnum.MULTIPLE_CHOICE,
                survey_id=second_survey.id
            )
            q5.set_options(['Комедия', 'Драма', 'Боевик', 'Фантастика', 'Ужасы'], has_other=True)
            db.session.add(q5)
            
            # Вопрос 3: Текстовый ответ
            q6 = Question(
                question_text='Чем вы любите заниматься в свободное время?',
                question_type=QuestionTypeEnum.TEXT,
                survey_id=second_survey.id
            )
            db.session.add(q6)
            
            db.session.commit()
            
            # Создаем заблокированного пользователя для демонстрации
            blocked_user = User(username='blocked', email='blocked@example.com', role=RoleEnum.USER, is_blocked=True)
            blocked_user.set_password('blocked123')
            db.session.add(blocked_user)
            db.session.commit()
                
        except Exception as e:
            print(f"Ошибка при инициализации базы данных: {e}")
            import traceback
            traceback.print_exc()
            raise e

if __name__ == '__main__':
    app = create_app()
    init_database(app)
    
    # Запускаем приложение
    app.run(
        debug=True,
        host='0.0.0.0',
        port=5000,
    )
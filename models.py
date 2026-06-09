from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
import enum
from collections import Counter
import json
from datetime import datetime


db = SQLAlchemy()

class RoleEnum(enum.Enum):
    USER = 'обычный'
    ADMIN = 'админ'
    
    def __str__(self):
        return self.value

class QuestionTypeEnum(enum.Enum):
    TEXT = 'text'           # Текстовый ответ
    SINGLE_CHOICE = 'single'  # Выбор одного из многих
    MULTIPLE_CHOICE = 'multiple'  # Выбор нескольких из многих
    
    def __str__(self):
        return self.value

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.Enum(RoleEnum), default=RoleEnum.USER)
    is_blocked = db.Column(db.Boolean, default=False)
    blocked_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    surveys = db.relationship('Survey', backref='author', lazy=True, cascade='all, delete-orphan')
    answers = db.relationship('Answer', backref='user', lazy=True)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_admin(self):
        return self.role == RoleEnum.ADMIN
    
    def block(self):
        self.is_blocked = True
        self.blocked_at = datetime.utcnow()
    
    def unblock(self):
        self.is_blocked = False
        self.blocked_at = None
    
    def can_access_survey(self, survey):
        if self.is_admin():
            return True
        if self.is_blocked:
            return False
        if survey.author.is_blocked:
            return False
        return True

class Survey(db.Model):
    __tablename__ = 'surveys'
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    questions = db.relationship('Question', backref='survey', lazy=True, cascade='all, delete-orphan')
    
    def get_results(self):
        # Получение результатов опроса
        results = {}
        for question in self.questions:
            answers_list = []
            
            for answer in question.answers:
                try:
                    answer_data = json.loads(answer.answer_text)
                    
                    if question.question_type == QuestionTypeEnum.MULTIPLE_CHOICE:
                        if isinstance(answer_data, list):
                            answers_list.extend(answer_data)
                        else:
                            answers_list.append(str(answer_data))
                    elif question.question_type == QuestionTypeEnum.SINGLE_CHOICE:
                        answers_list.append(str(answer_data))
                    else:
                        answers_list.append(str(answer_data))
                        
                except (json.JSONDecodeError, TypeError):
                    answers_list.append(answer.answer_text)
            
            answer_counts = dict(Counter(answers_list))
            
            results[question.id] = {
                'question_text': question.question_text,
                'question_type': question.question_type.value,
                'options': question.get_options() if question.has_options() else [],
                'total_answers': len(answers_list),
                'answers': answers_list,
                'answer_counts': answer_counts,
                'has_other': question.has_other_option()
            }
        
        return results
    
    def is_visible_to_user(self, user):
        # Проверяет, виден ли опрос пользователю
        if user.is_admin():
            return True
        if self.author.is_blocked:
            return False
        return True

class Question(db.Model):
    __tablename__ = 'questions'
    
    id = db.Column(db.Integer, primary_key=True)
    question_text = db.Column(db.String(500), nullable=False)
    question_type = db.Column(db.Enum(QuestionTypeEnum), default=QuestionTypeEnum.TEXT)
    options_json = db.Column(db.Text, nullable=True)
    survey_id = db.Column(db.Integer, db.ForeignKey('surveys.id'), nullable=False)
    
    answers = db.relationship('Answer', backref='question', lazy=True, cascade='all, delete-orphan')
    
    def set_options(self, options, has_other=False):
        # Сохраняет варианты ответов как JSON
        clean_options = []
        if options:
            for opt in options:
                if opt and opt.strip() and opt != '__other__':
                    clean_options.append(opt.strip())
        
        if has_other:
            clean_options.append('__other__')
        
        self.options_json = json.dumps(clean_options) if clean_options else None
    
    def get_options(self):
        # Возвращает варианты ответов из JSON
        if self.options_json:
            options = json.loads(self.options_json)
            return [opt for opt in options if opt != '__other__']
        return []
    
    def has_options(self):
        # Проверяет, есть ли варианты ответов
        return self.question_type in [QuestionTypeEnum.SINGLE_CHOICE, QuestionTypeEnum.MULTIPLE_CHOICE] and self.options_json is not None
    
    def has_other_option(self):
        # Проверяет, есть ли вариант 'Другое'
        if self.options_json:
            options = json.loads(self.options_json)
            return '__other__' in options
        return False

class Answer(db.Model):
    __tablename__ = 'answers'
    
    id = db.Column(db.Integer, primary_key=True)
    answer_text = db.Column(db.Text, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey('questions.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
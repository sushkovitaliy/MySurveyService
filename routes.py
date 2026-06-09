from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_user, logout_user, login_required, current_user
from models import db, User, Survey, Question, Answer, RoleEnum, QuestionTypeEnum
from auth import admin_required
import json

bp = Blueprint('main', __name__)

@bp.route('/')
def index():
    # Показываем только опросы, которые доступны текущему пользователю
    if current_user.is_authenticated:
        if current_user.is_admin():
            surveys = Survey.query.all()
        else:
            from sqlalchemy import and_
            surveys = Survey.query.join(User).filter(
                and_(
                    User.is_blocked == False,
                    Survey.author_id == User.id
                )
            ).all()
    else:
        from sqlalchemy import and_
        surveys = Survey.query.join(User).filter(
            and_(
                User.is_blocked == False,
                Survey.author_id == User.id
            )
        ).all()
    
    return render_template('index.html', surveys=surveys)

@bp.route('/login', methods=['GET', 'POST'])
def login():    
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            if user.is_blocked:
                flash('Ваш аккаунт заблокирован. Обратитесь к администратору.', 'danger')
                return render_template('login.html')
            
            login_user(user)
            flash(f'Добро пожаловать, {user.username}!', 'success')
            next_page = request.args.get('next')
            return redirect(next_page if next_page else url_for('main.index'))
        else:
            flash('Неверное имя пользователя или пароль', 'danger')
    
    return render_template('login.html')

@bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        password2 = request.form.get('password2')
        
        if password != password2:
            flash('Пароли не совпадают', 'danger')
            return render_template('register.html')
        
        if User.query.filter_by(username=username).first():
            flash('Пользователь с таким именем уже существует', 'danger')
            return render_template('register.html')
        
        if User.query.filter_by(email=email).first():
            flash('Пользователь с таким email уже существует', 'danger')
            return render_template('register.html')
        
        user = User(username=username, email=email)
        user.set_password(password)
        
        if User.query.count() == 0:
            user.role = RoleEnum.ADMIN
            flash('Вы зарегистрированы как администратор!', 'success')
        
        db.session.add(user)
        db.session.commit()
        
        login_user(user)
        flash('Регистрация успешно завершена!', 'success')
        return redirect(url_for('main.index'))
    
    return render_template('register.html')

@bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('main.index'))

@bp.route('/create_survey', methods=['GET', 'POST'])
@login_required
def create_survey():
    if current_user.is_blocked:
        flash('Ваш аккаунт заблокирован. Вы не можете создавать новые опросы.', 'danger')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        
        if not title:
            flash('Название опроса обязательно', 'danger')
            return render_template('create_survey.html')
        
        survey = Survey(title=title, description=description, author_id=current_user.id)
        db.session.add(survey)
        db.session.flush()
        
        # Получаем все данные о вопросах
        questions_text = request.form.getlist('question_text[]')
        questions_types = request.form.getlist('question_type[]')
        
        valid_questions_count = 0
        
        for i, q_text in enumerate(questions_text):
            q_text = q_text.strip()
            if not q_text:
                continue
            
            q_type = questions_types[i] if i < len(questions_types) else 'text'
            
            # Создаем вопрос
            question = Question(
                question_text=q_text,
                question_type=QuestionTypeEnum(q_type),
                survey_id=survey.id
            )
            
            if q_type in ['single', 'multiple']:
                # Пробуем разные варианты ключей
                options_key1 = f'options_{i}[]'
                options_key2 = f'options_{i}'
                
                options = []
                if options_key1 in request.form:
                    options = request.form.getlist(options_key1)
                elif options_key2 in request.form:
                    val = request.form.get(options_key2)
                    if val:
                        options = [val]
                
                options = [opt.strip() for opt in options if opt and opt.strip()]
                
                has_other_key = f'has_other_{i}'
                has_other = request.form.get(has_other_key) == 'on'
                
                if options or has_other:
                    question.set_options(options, has_other)
                else:
                    question.question_type = QuestionTypeEnum.TEXT
            
            db.session.add(question)
            valid_questions_count += 1
        
        
        if valid_questions_count == 0:
            db.session.rollback()
            flash('Добавьте хотя бы один вопрос', 'danger')
            return render_template('create_survey.html')
        
        db.session.commit()
        flash('Опрос успешно создан!', 'success')
        return redirect(url_for('main.index'))
    
    return render_template('create_survey.html')

@bp.route('/survey/<int:survey_id>', methods=['GET', 'POST'])
@login_required
def take_survey(survey_id):
    survey = Survey.query.get_or_404(survey_id)
    
    if not survey.is_visible_to_user(current_user):
        flash('Этот опрос недоступен', 'danger')
        return redirect(url_for('main.index'))
    
    if current_user.is_blocked:
        flash('Ваш аккаунт заблокирован. Вы не можете проходить опросы.', 'danger')
        return redirect(url_for('main.index'))
    
    existing_answers = Answer.query.filter_by(user_id=current_user.id).join(Question).filter(Question.survey_id == survey_id).first()
    if existing_answers:
        flash('Вы уже проходили этот опрос', 'warning')
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        answers_saved = False
        
        for question in survey.questions:
            answer_value = None
            
            if question.question_type == QuestionTypeEnum.TEXT:
                answer_value = request.form.get(f'question_{question.id}', '').strip()
                
            elif question.question_type == QuestionTypeEnum.SINGLE_CHOICE:
                selected = request.form.get(f'question_{question.id}')
                other_text = request.form.get(f'question_{question.id}_other', '').strip()
                
                if selected == '__other__' and other_text:
                    answer_value = other_text
                elif selected and selected != '__other__':
                    answer_value = selected
                    
            elif question.question_type == QuestionTypeEnum.MULTIPLE_CHOICE:
                selected_options = request.form.getlist(f'question_{question.id}')
                other_text = request.form.get(f'question_{question.id}_other', '').strip()
                
                # Обрабатываем выбор "Другое"
                if other_text:
                    if '__other__' in selected_options:
                        selected_options.remove('__other__')
                    selected_options.append(f"Другое: {other_text}")
                else:
                    selected_options = [opt for opt in selected_options if opt != '__other__']
                
                if selected_options:
                    answer_value = json.dumps(selected_options)
            
            if answer_value and (isinstance(answer_value, str) and answer_value.strip()) or (isinstance(answer_value, list) and answer_value):
                answer = Answer(
                    answer_text=answer_value if isinstance(answer_value, str) else json.dumps(answer_value),
                    user_id=current_user.id,
                    question_id=question.id
                )
                db.session.add(answer)
                answers_saved = True
        
        if answers_saved:
            db.session.commit()
            flash('Спасибо за участие в опросе!', 'success')
        else:
            flash('Вы не ответили ни на один вопрос', 'warning')
        
        return redirect(url_for('main.index'))
    
    return render_template('survey.html', survey=survey)

@bp.route('/results/<int:survey_id>')
@login_required
def results(survey_id):
    survey = Survey.query.get_or_404(survey_id)
    
    if survey.author_id != current_user.id:
        flash('Только автор опроса может просматривать результаты', 'danger')
        return redirect(url_for('main.index'))
    
    if survey.author.is_blocked:
        flash('Автор опроса заблокирован, результаты недоступны', 'danger')
        return redirect(url_for('main.index'))
    
    results_data = survey.get_results()
    return render_template('results.html', survey=survey, results=results_data)

@bp.route('/my_surveys')
@login_required
def my_surveys():
    if current_user.is_blocked:
        flash('Ваш аккаунт заблокирован', 'danger')
        return redirect(url_for('main.index'))
    
    surveys = Survey.query.filter_by(author_id=current_user.id).all()
    return render_template('my_surveys.html', surveys=surveys)


# ============= Функционал администратора =============
@bp.route('/admin/users')
@admin_required
def admin_users():
    users = User.query.all()
    return render_template('admin/users.html', users=users)

@bp.route('/admin/block_user/<int:user_id>', methods=['POST'])
@admin_required
def block_user(user_id):
    user = User.query.get_or_404(user_id)
    
    if user.id == current_user.id:
        flash('Вы не можете заблокировать самого себя', 'danger')
        return redirect(url_for('main.admin_users'))
    
    if user.is_admin():
        flash('Нельзя заблокировать администратора', 'danger')
        return redirect(url_for('main.admin_users'))
    
    user.block()
    db.session.commit()
    flash(f'Пользователь {user.username} заблокирован', 'success')
    return redirect(url_for('main.admin_users'))

@bp.route('/admin/unblock_user/<int:user_id>', methods=['POST'])
@admin_required
def unblock_user(user_id):
    user = User.query.get_or_404(user_id)
    user.unblock()
    db.session.commit()
    flash(f'Пользователь {user.username} разблокирован', 'success')
    return redirect(url_for('main.admin_users'))

@bp.route('/admin/delete_user/<int:user_id>', methods=['POST'])
@admin_required
def delete_user(user_id):
    user = User.query.get_or_404(user_id)
    
    if user.id == current_user.id:
        flash('Вы не можете удалить самого себя', 'danger')
        return redirect(url_for('main.admin_users'))
    
    if user.is_admin():
        flash('Нельзя удалить администратора', 'danger')
        return redirect(url_for('main.admin_users'))
    
    username = user.username
    db.session.delete(user)
    db.session.commit()
    
    flash(f'Пользователь {username} и все его опросы удалены', 'success')
    return redirect(url_for('main.admin_users'))

@bp.route('/admin/surveys')
@admin_required
def admin_surveys():
    surveys = Survey.query.filter(Survey.author_id != current_user.id).all()
    return render_template('admin/surveys.html', surveys=surveys)

@bp.route('/admin/delete_survey/<int:survey_id>', methods=['POST'])
@admin_required
def admin_delete_survey(survey_id):
    survey = Survey.query.get_or_404(survey_id)
    
    if survey.author_id == current_user.id:
        flash('Вы можете удалить свой опрос через раздел "Мои опросы"', 'warning')
        return redirect(url_for('main.admin_surveys'))
    
    survey_title = survey.title
    author_name = survey.author.username
    
    db.session.delete(survey)
    db.session.commit()
    
    flash(f'Опрос "{survey_title}" пользователя {author_name} удален', 'success')
    return redirect(url_for('main.admin_surveys'))

@bp.route('/get_question_form')
@login_required
def get_question_form():
    # Возвращает HTML форму для нового вопроса
    question_index = request.args.get('index', 0, type=int)
    return render_template('question_form.html', index=question_index)

@bp.route('/delete_my_survey/<int:survey_id>', methods=['POST'])
@login_required
def delete_my_survey(survey_id):
    survey = Survey.query.get_or_404(survey_id)
    
    if survey.author_id != current_user.id:
        flash('Вы можете удалять только свои опросы', 'danger')
        return redirect(url_for('main.index'))
    
    survey_title = survey.title
    db.session.delete(survey)
    db.session.commit()
    
    flash(f'Опрос "{survey_title}" удален', 'success')
    return redirect(url_for('main.my_surveys'))
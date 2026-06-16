from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import hashlib
import os
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'sporttrack_secret_key_2026'

DATABASE = 'sporttrack.db'

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    
    c.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            login TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL,
            city TEXT,
            birth_date TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            city TEXT NOT NULL,
            sport_type TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            max_participants INTEGER DEFAULT 50,
            status TEXT DEFAULT 'open',
            scoring_formula TEXT DEFAULT 'sum',
            organizer_id INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS age_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER,
            name TEXT NOT NULL,
            age_min INTEGER,
            age_max INTEGER
        );
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            athlete_id INTEGER,
            event_id INTEGER,
            age_category_id INTEGER,
            status TEXT DEFAULT 'pending',
            comment TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            athlete_id INTEGER,
            event_id INTEGER,
            judge_id INTEGER,
            technique REAL DEFAULT 0,
            artistry REAL DEFAULT 0,
            image REAL DEFAULT 0,
            total REAL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS event_judges (
            event_id INTEGER,
            judge_id INTEGER
        );
    ''')
    
    def hash_pw(pw):
        return hashlib.sha256(pw.encode()).hexdigest()
    
    users = [
        ('admin', hash_pw('admin123'), 'Суперадмін', 'admin', None, None),
        ('viewer', hash_pw('1234'), 'Глядач', 'viewer', None, None),
    ]
    for u in users:
        try:
            c.execute('INSERT INTO users (login,password,full_name,role,city,birth_date) VALUES (?,?,?,?,?,?)', u)
        except:
            pass


    conn.commit()
    conn.close()

def hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        login_val = request.form.get('login')
        password = request.form.get('password')
        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE login=? AND password=?',
                           (login_val, hash_pw(password))).fetchone()
        conn.close()
        if user:
            session['user_id'] = user['id']
            session['role'] = user['role']
            session['full_name'] = user['full_name']
            return redirect(url_for('dashboard'))
        flash('Невірний логін або пароль', 'danger')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        full_name = request.form.get('full_name')
        login_val = request.form.get('login')
        password = request.form.get('password')
        city = request.form.get('city')
        birth_date = request.form.get('birth_date')
        conn = get_db()
        try:
            conn.execute('INSERT INTO users (login,password,full_name,role,city,birth_date) VALUES (?,?,?,?,?,?)',
                        (login_val, hash_pw(password), full_name, 'athlete', city, birth_date))
            conn.commit()
            flash('Реєстрацію успішно завершено! Увійдіть до системи.', 'success')
            return redirect(url_for('login'))
        except:
            flash('Такий логін вже існує', 'danger')
        finally:
            conn.close()
    return render_template('register.html')

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    role = session.get('role')
    if role == 'admin':
        return redirect(url_for('admin_dashboard'))
    elif role == 'organizer':
        return redirect(url_for('organizer_dashboard'))
    elif role in ('judge', 'head_judge'):
        return redirect(url_for('judge_dashboard'))
    elif role == 'athlete':
        return redirect(url_for('athlete_dashboard'))
    else:
        return redirect(url_for('results'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/organizer')
def organizer_dashboard():
    if session.get('role') != 'organizer':
        return redirect(url_for('dashboard'))
    conn = get_db()
    events = conn.execute('SELECT * FROM events WHERE organizer_id=? ORDER BY start_date DESC',
                         (session['user_id'],)).fetchall()
    pending = conn.execute('''SELECT a.*, u.full_name, e.name as event_name 
                              FROM applications a 
                              JOIN users u ON a.athlete_id=u.id 
                              JOIN events e ON a.event_id=e.id 
                              WHERE a.status="pending" AND e.organizer_id=?''',
                          (session['user_id'],)).fetchall()
    conn.close()
    return render_template('organizer.html', events=events, pending=pending)

@app.route('/organizer/event/new', methods=['GET','POST'])
def new_event():
    if session.get('role') not in ('organizer', 'admin'):
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        conn = get_db()
        organizer_id = request.form.get('organizer_id') if session.get('role') == 'admin' else session['user_id']
        cursor = conn.execute('''INSERT INTO events (name,city,sport_type,start_date,end_date,max_participants,status,scoring_formula,organizer_id)
                        VALUES (?,?,?,?,?,?,?,?,?)''',
                    (request.form['name'], request.form['city'], request.form['sport_type'],
                     request.form['start_date'], request.form['end_date'],
                     request.form['max_participants'], request.form['status'],
                     request.form['scoring_formula'], organizer_id))
        event_id = cursor.lastrowid
        categories = request.form.get('categories', '')
        for cat in categories.split('\n'):
            cat = cat.strip()
            if cat:
                conn.execute('INSERT INTO age_categories (event_id, name) VALUES (?,?)', (event_id, cat))
        conn.commit()
        conn.close()
        flash('Захід створено!', 'success')
        if session.get('role') == 'admin':
            return redirect(url_for('admin_dashboard'))
        return redirect(url_for('organizer_dashboard'))
    conn = get_db()
    organizers = conn.execute('SELECT * FROM users WHERE role="organizer"').fetchall() if session.get('role') == 'admin' else []
    conn.close()
    return render_template('new_event.html', organizers=organizers, is_admin=session.get('role')=='admin')

@app.route('/organizer/application/<int:app_id>/<action>')
def manage_application(app_id, action):
    if session.get('role') != 'organizer':
        return redirect(url_for('dashboard'))
    status = 'approved' if action == 'approve' else 'rejected'
    conn = get_db()
    conn.execute('UPDATE applications SET status=? WHERE id=?', (status, app_id))
    conn.commit()
    conn.close()
    flash('Статус заявки оновлено', 'success')
    return redirect(url_for('organizer_dashboard'))

@app.route('/judge')
def judge_dashboard():
    if session.get('role') not in ('judge', 'head_judge'):
        return redirect(url_for('dashboard'))
    conn = get_db()
    events = conn.execute('''SELECT e.* FROM events e 
                             JOIN event_judges ej ON e.id=ej.event_id 
                             WHERE ej.judge_id=?''', (session['user_id'],)).fetchall()
    conn.close()
    return render_template('judge.html', events=events)

@app.route('/judge/scores/<int:event_id>', methods=['GET','POST'])
def enter_scores(event_id):
    if session.get('role') not in ('judge', 'head_judge'):
        return redirect(url_for('dashboard'))
    conn = get_db()
    if request.method == 'POST':
        for key, val in request.form.items():
            if key.startswith('technique_'):
                athlete_id = int(key.split('_')[1])
                technique = float(request.form.get(f'technique_{athlete_id}', 0))
                artistry = float(request.form.get(f'artistry_{athlete_id}', 0))
                image = float(request.form.get(f'image_{athlete_id}', 0))
                total = technique + artistry + image
                existing = conn.execute('SELECT id FROM scores WHERE athlete_id=? AND event_id=? AND judge_id=?',
                                       (athlete_id, event_id, session['user_id'])).fetchone()
                if existing:
                    conn.execute('UPDATE scores SET technique=?,artistry=?,image=?,total=? WHERE id=?',
                                (technique, artistry, image, total, existing['id']))
                else:
                    conn.execute('INSERT INTO scores (athlete_id,event_id,judge_id,technique,artistry,image,total) VALUES (?,?,?,?,?,?,?)',
                                (athlete_id, event_id, session['user_id'], technique, artistry, image, total))
        conn.commit()
        flash('Оцінки збережено!', 'success')
    athletes = conn.execute('''SELECT u.* FROM users u 
                               JOIN applications a ON u.id=a.athlete_id 
                               WHERE a.event_id=? AND a.status="approved"''', (event_id,)).fetchall()
    event = conn.execute('SELECT * FROM events WHERE id=?', (event_id,)).fetchone()
    scores = conn.execute('SELECT * FROM scores WHERE event_id=? AND judge_id=?',
                         (event_id, session['user_id'])).fetchall()
    scores_dict = {s['athlete_id']: s for s in scores}
    conn.close()
    return render_template('scores.html', athletes=athletes, event=event, scores_dict=scores_dict)

@app.route('/athlete')
def athlete_dashboard():
    if session.get('role') != 'athlete':
        return redirect(url_for('dashboard'))
    conn = get_db()
    applications = conn.execute('''SELECT a.*, e.name as event_name, e.city, e.start_date, e.sport_type
                                   FROM applications a JOIN events e ON a.event_id=e.id
                                   WHERE a.athlete_id=? ORDER BY a.created_at DESC''',
                                (session['user_id'],)).fetchall()
    my_scores = conn.execute('''SELECT s.*, e.name as event_name FROM scores s 
                                JOIN events e ON s.event_id=e.id
                                WHERE s.athlete_id=?''', (session['user_id'],)).fetchall()
    conn.close()
    return render_template('athlete.html', applications=applications, my_scores=my_scores)

@app.route('/events')
def events_list():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    conn = get_db()
    city = request.args.get('city', '')
    sport = request.args.get('sport', '')
    query = 'SELECT * FROM events WHERE 1=1'
    params = []
    if city:
        query += ' AND city=?'
        params.append(city)
    if sport:
        query += ' AND sport_type=?'
        params.append(sport)
    events = conn.execute(query + ' ORDER BY start_date', params).fetchall()
    cities = conn.execute('SELECT DISTINCT city FROM events').fetchall()
    sports = conn.execute('SELECT DISTINCT sport_type FROM events').fetchall()
    conn.close()
    return render_template('events.html', events=events, cities=cities, sports=sports, city=city, sport=sport)

@app.route('/events/<int:event_id>')
def event_detail(event_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    conn = get_db()
    event = conn.execute('SELECT * FROM events WHERE id=?', (event_id,)).fetchone()
    application = None
    if session.get('role') == 'athlete':
        application = conn.execute('SELECT * FROM applications WHERE athlete_id=? AND event_id=?',
                                  (session['user_id'], event_id)).fetchone()
    participants_count = conn.execute('SELECT COUNT(*) as cnt FROM applications WHERE event_id=? AND status="approved"',
                                     (event_id,)).fetchone()['cnt']
    categories = conn.execute('SELECT * FROM age_categories WHERE event_id=?', (event_id,)).fetchall()
    results = conn.execute('''SELECT u.full_name, u.city, SUM(s.total) as total_score,
                              RANK() OVER (ORDER BY SUM(s.total) DESC) as place
                              FROM scores s JOIN users u ON s.athlete_id=u.id
                              WHERE s.event_id=? GROUP BY s.athlete_id ORDER BY total_score DESC''',
                           (event_id,)).fetchall()
    conn.close()
    return render_template('event_detail.html', event=event, application=application,
                          participants_count=participants_count, results=results, categories=categories)

@app.route('/events/<int:event_id>/apply', methods=['POST'])
def apply_event(event_id):
    if session.get('role') != 'athlete':
        return redirect(url_for('dashboard'))
    conn = get_db()
    existing = conn.execute('SELECT id FROM applications WHERE athlete_id=? AND event_id=?',
                           (session['user_id'], event_id)).fetchone()
    if not existing:
        category_id = request.form.get('category_id')
        conn.execute('INSERT INTO applications (athlete_id,event_id,age_category_id,status) VALUES (?,?,?,?)',
                    (session['user_id'], event_id, category_id, 'pending'))
        conn.commit()
        flash('Заявку подано!', 'success')
    else:
        flash('Ви вже подали заявку', 'warning')
    conn.close()
    return redirect(url_for('event_detail', event_id=event_id))

@app.route('/results')
def results():
    conn = get_db()
    event_id = request.args.get('event_id', '')
    events = conn.execute('SELECT * FROM events WHERE status="completed"').fetchall()
    results = []
    if event_id:
        results = conn.execute('''SELECT u.full_name, u.city, SUM(s.total) as total_score,
                                  RANK() OVER (ORDER BY SUM(s.total) DESC) as place
                                  FROM scores s JOIN users u ON s.athlete_id=u.id
                                  WHERE s.event_id=? GROUP BY s.athlete_id ORDER BY total_score DESC''',
                               (event_id,)).fetchall()
    conn.close()
    return render_template('results.html', events=events, results=results, selected_event=event_id)

@app.route('/admin')
def admin_dashboard():
    if session.get('role') != 'admin':
        return redirect(url_for('dashboard'))
    conn = get_db()
    stats = {
        'users': conn.execute('SELECT COUNT(*) as cnt FROM users').fetchone()['cnt'],
        'organizers': conn.execute('SELECT COUNT(*) as cnt FROM users WHERE role="organizer"').fetchone()['cnt'],
        'athletes': conn.execute('SELECT COUNT(*) as cnt FROM users WHERE role="athlete"').fetchone()['cnt'],
        'judges': conn.execute('SELECT COUNT(*) as cnt FROM users WHERE role IN ("judge","head_judge")').fetchone()['cnt'],
        'events': conn.execute('SELECT COUNT(*) as cnt FROM events').fetchone()['cnt'],
        'events_open': conn.execute('SELECT COUNT(*) as cnt FROM events WHERE status="open"').fetchone()['cnt'],
        'applications': conn.execute('SELECT COUNT(*) as cnt FROM applications').fetchone()['cnt'],
    }
    organizers = conn.execute('SELECT * FROM users WHERE role="organizer" ORDER BY created_at DESC').fetchall()
    events = conn.execute('SELECT * FROM events ORDER BY start_date DESC').fetchall()
    conn.close()
    return render_template('admin.html', stats=stats, organizers=organizers, events=events)
    
@app.route('/admin/create_organizer', methods=['GET','POST'])
def create_organizer():
    if session.get('role') != 'admin':
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        full_name = request.form.get('full_name')
        login_val = request.form.get('login')
        password = request.form.get('password')
        city = request.form.get('city')
        conn = get_db()
        try:
            conn.execute('INSERT INTO users (login,password,full_name,role,city) VALUES (?,?,?,?,?)',
                        (login_val, hash_pw(password), full_name, 'organizer', city))
            conn.commit()
            flash('Організатора додано!', 'success')
            return redirect(url_for('admin_dashboard'))
        except:
            flash('Takyi login vzhe isnuie', 'danger')
        finally:
            conn.close()
    return render_template('create_organizer.html')

@app.route('/admin/delete_user/<int:user_id>')
def delete_user(user_id):
    if session.get('role') != 'admin':
        return redirect(url_for('dashboard'))
    conn = get_db()
    conn.execute('DELETE FROM users WHERE id=? AND role!="admin"', (user_id,))
    conn.commit()
    conn.close()
    flash('Korystuvacha vydaleno', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/delete_event/<int:event_id>')
def delete_event(event_id):
    if session.get('role') != 'admin':
        return redirect(url_for('dashboard'))
    conn = get_db()
    conn.execute('DELETE FROM events WHERE id=?', (event_id,))
    conn.execute('DELETE FROM applications WHERE event_id=?', (event_id,))
    conn.execute('DELETE FROM scores WHERE event_id=?', (event_id,))
    conn.execute('DELETE FROM age_categories WHERE event_id=?', (event_id,))
    conn.execute('DELETE FROM event_judges WHERE event_id=?', (event_id,))
    conn.commit()
    conn.close()
    flash('Захід видалено', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/edit_event/<int:event_id>', methods=['GET','POST'])
def edit_event(event_id):
    if session.get('role') != 'admin':
        return redirect(url_for('dashboard'))
    conn = get_db()
    event = conn.execute('SELECT * FROM events WHERE id=?', (event_id,)).fetchone()
    if request.method == 'POST':
        conn.execute('''UPDATE events SET name=?, city=?, sport_type=?, start_date=?,
                        end_date=?, max_participants=?, status=?, scoring_formula=?
                        WHERE id=?''',
                    (request.form['name'], request.form['city'], request.form['sport_type'],
                     request.form['start_date'], request.form['end_date'],
                     request.form['max_participants'], request.form['status'],
                     request.form['scoring_formula'], event_id))
        conn.commit()
        conn.close()
        flash('Захід оновлено', 'success')
        return redirect(url_for('admin_dashboard'))
    conn.close()
    return render_template('edit_event.html', event=event)

@app.route('/admin/judges')
def admin_judges():
    if session.get('role') != 'admin':
        return redirect(url_for('dashboard'))
    conn = get_db()
    judges = conn.execute('SELECT * FROM users WHERE role IN ("judge","head_judge") ORDER BY created_at DESC').fetchall()
    conn.close()
    return render_template('admin_judges.html', judges=judges)

@app.route('/admin/edit_judge/<int:user_id>', methods=['GET','POST'])
def edit_judge(user_id):
    if session.get('role') != 'admin':
        return redirect(url_for('dashboard'))
    conn = get_db()
    judge = conn.execute('SELECT * FROM users WHERE id=?', (user_id,)).fetchone()
    if request.method == 'POST':
        new_password = request.form.get('password')
        if new_password:
            conn.execute('UPDATE users SET full_name=?, city=?, role=?, password=? WHERE id=?',
                        (request.form['full_name'], request.form['city'],
                         request.form['role'], hash_pw(new_password), user_id))
        else:
            conn.execute('UPDATE users SET full_name=?, city=?, role=? WHERE id=?',
                        (request.form['full_name'], request.form['city'],
                         request.form['role'], user_id))
        conn.commit()
        conn.close()
        flash('Дані судді оновлено', 'success')
        return redirect(url_for('admin_judges'))
    conn.close()
    return render_template('edit_judge.html', judge=judge)

@app.route('/admin/delete_judge/<int:user_id>')
def delete_judge(user_id):
    if session.get('role') != 'admin':
        return redirect(url_for('dashboard'))
    conn = get_db()
    conn.execute('DELETE FROM users WHERE id=? AND role IN ("judge","head_judge")', (user_id,))
    conn.execute('DELETE FROM event_judges WHERE judge_id=?', (user_id,))
    conn.commit()
    conn.close()
    flash('Суддю видалено', 'success')
    return redirect(url_for('admin_judges'))

@app.route('/admin/edit_organizer/<int:user_id>', methods=['GET','POST'])
def edit_organizer(user_id):
    if session.get('role') != 'admin':
        return redirect(url_for('dashboard'))
    conn = get_db()
    organizer = conn.execute('SELECT * FROM users WHERE id=?', (user_id,)).fetchone()
    if request.method == 'POST':
        new_password = request.form.get('password')
        if new_password:
            conn.execute('UPDATE users SET full_name=?, city=?, login=?, password=? WHERE id=?',
                        (request.form['full_name'], request.form['city'],
                         request.form['login'], hash_pw(new_password), user_id))
        else:
            conn.execute('UPDATE users SET full_name=?, city=?, login=? WHERE id=?',
                        (request.form['full_name'], request.form['city'],
                         request.form['login'], user_id))
        conn.commit()
        conn.close()
        flash('Дані організатора оновлено', 'success')
        return redirect(url_for('admin_dashboard'))
    conn.close()
    return render_template('edit_organizer.html', organizer=organizer)

@app.route('/admin/users')
def admin_users():
    if session.get('role') != 'admin':
        return redirect(url_for('dashboard'))
    conn = get_db()
    role_filter = request.args.get('role', '')
    if role_filter:
        users = conn.execute('SELECT * FROM users WHERE role=? ORDER BY created_at DESC', (role_filter,)).fetchall()
    else:
        users = conn.execute('SELECT * FROM users ORDER BY created_at DESC').fetchall()
    conn.close()
    return render_template('admin_users.html', users=users, role_filter=role_filter)

@app.route('/organizer/event/<int:event_id>/judges', methods=['GET','POST'])
def manage_event_judges(event_id):
    if session.get('role') != 'organizer':
        return redirect(url_for('dashboard'))
    conn = get_db()
    event = conn.execute('SELECT * FROM events WHERE id=? AND organizer_id=?',
                        (event_id, session['user_id'])).fetchone()
    if not event:
        return redirect(url_for('organizer_dashboard'))
    if request.method == 'POST':
        action = request.form.get('action')
        judge_id = request.form.get('judge_id')
        if action == 'add':
            existing = conn.execute('SELECT * FROM event_judges WHERE event_id=? AND judge_id=?',
                                   (event_id, judge_id)).fetchone()
            if not existing:
                conn.execute('INSERT INTO event_judges (event_id, judge_id) VALUES (?,?)',
                            (event_id, judge_id))
                conn.commit()
                flash('Суддю призначено на захід', 'success')
        elif action == 'remove':
            conn.execute('DELETE FROM event_judges WHERE event_id=? AND judge_id=?',
                        (event_id, judge_id))
            conn.commit()
            flash('Суддю знято з заходу', 'success')
    assigned_judges = conn.execute('''SELECT u.* FROM users u
                                     JOIN event_judges ej ON u.id=ej.judge_id
                                     WHERE ej.event_id=?''', (event_id,)).fetchall()
    assigned_ids = [j['id'] for j in assigned_judges]
    all_judges = conn.execute('SELECT * FROM users WHERE role IN ("judge","head_judge")').fetchall()
    available_judges = [j for j in all_judges if j['id'] not in assigned_ids]
    conn.close()
    return render_template('event_judges.html', event=event, assigned_judges=assigned_judges,
                          available_judges=available_judges)

@app.route('/organizer/create_judge', methods=['GET','POST'])
def create_judge():
    if session.get('role') != 'organizer':
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        conn = get_db()
        try:
            conn.execute('INSERT INTO users (login,password,full_name,role,city) VALUES (?,?,?,?,?)',
                        (request.form['login'], hash_pw(request.form['password']),
                         request.form['full_name'], request.form['role'], request.form['city']))
            conn.commit()
            flash('Суддю створено!', 'success')
            return redirect(url_for('organizer_dashboard'))
        except:
            flash('Такий логін вже існує', 'danger')
        finally:
            conn.close()
    return render_template('create_judge.html')

@app.route('/organizer/event/<int:event_id>/edit', methods=['GET','POST'])
def organizer_edit_event(event_id):
    if session.get('role') != 'organizer':
        return redirect(url_for('dashboard'))
    conn = get_db()
    event = conn.execute('SELECT * FROM events WHERE id=? AND organizer_id=?',
                        (event_id, session['user_id'])).fetchone()
    if not event:
        return redirect(url_for('organizer_dashboard'))
    if request.method == 'POST':
        conn.execute('''UPDATE events SET name=?, city=?, sport_type=?, start_date=?,
                        end_date=?, max_participants=?, status=?, scoring_formula=?
                        WHERE id=?''',
                    (request.form['name'], request.form['city'], request.form['sport_type'],
                     request.form['start_date'], request.form['end_date'],
                     request.form['max_participants'], request.form['status'],
                     request.form['scoring_formula'], event_id))
        conn.execute('DELETE FROM age_categories WHERE event_id=?', (event_id,))
        categories = request.form.get('categories', '')
        for cat in categories.split('\n'):
            cat = cat.strip()
            if cat:
                conn.execute('INSERT INTO age_categories (event_id, name) VALUES (?,?)',
                            (event_id, cat))
        conn.commit()
        conn.close()
        flash('Захід оновлено', 'success')
        return redirect(url_for('organizer_dashboard'))
    categories = conn.execute('SELECT * FROM age_categories WHERE event_id=?',
                             (event_id,)).fetchall()
    categories_text = '\n'.join([c['name'] for c in categories])
    conn.close()
    return render_template('organizer_edit_event.html', event=event,
                          categories_text=categories_text)

@app.route('/organizer/event/<int:event_id>/participants')
def event_participants(event_id):
    if session.get('role') != 'organizer':
        return redirect(url_for('dashboard'))
    conn = get_db()
    event = conn.execute('SELECT * FROM events WHERE id=? AND organizer_id=?',
                        (event_id, session['user_id'])).fetchone()
    if not event:
        return redirect(url_for('organizer_dashboard'))
    applications = conn.execute('''SELECT a.*, u.full_name, u.city, u.birth_date,
                                   ac.name as category_name
                                   FROM applications a
                                   JOIN users u ON a.athlete_id=u.id
                                   LEFT JOIN age_categories ac ON a.age_category_id=ac.id
                                   WHERE a.event_id=?
                                   ORDER BY a.created_at DESC''', (event_id,)).fetchall()
    conn.close()
    return render_template('event_participants.html', event=event, applications=applications)

@app.route('/organizer/application/<int:app_id>/approve')
def approve_application(app_id):
    if session.get('role') != 'organizer':
        return redirect(url_for('dashboard'))
    conn = get_db()
    app_data = conn.execute('SELECT * FROM applications WHERE id=?', (app_id,)).fetchone()
    conn.execute('UPDATE applications SET status="approved", comment="" WHERE id=?', (app_id,))
    conn.commit()
    conn.close()
    flash('Заявку прийнято', 'success')
    return redirect(url_for('event_participants', event_id=app_data['event_id']))

@app.route('/organizer/application/<int:app_id>/reject', methods=['POST'])
def reject_application(app_id):
    if session.get('role') != 'organizer':
        return redirect(url_for('dashboard'))
    comment = request.form.get('comment', '')
    conn = get_db()
    app_data = conn.execute('SELECT * FROM applications WHERE id=?', (app_id,)).fetchone()
    conn.execute('UPDATE applications SET status="rejected", comment=? WHERE id=?',
                (comment, app_id))
    conn.commit()
    conn.close()
    flash('Заявку відхилено', 'success')
    return redirect(url_for('event_participants', event_id=app_data['event_id']))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
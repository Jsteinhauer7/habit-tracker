from flask import Flask, render_template, request, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from datetime import date, timedelta
from calendar import monthrange
import os
import csv
from flask import Response

app = Flask(__name__)
database_url = os.environ.get('DATABASE_URL', 'sqlite:///' + os.path.join(os.path.dirname(os.path.abspath(__file__)), 'habits.db'))
if database_url.startswith('postgres://'):
    database_url = database_url.replace('postgres://', 'postgresql://', 1)
app.config['SQLALCHEMY_DATABASE_URI'] = database_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

CATEGORIES = ['General', 'Health', 'Work', 'Personal', 'Fitness', 'Learning']

CATEGORY_ICONS = {
    'General': '⭐',
    'Health': '🏥',
    'Work': '💼',
    'Personal': '🌱',
    'Fitness': '💪',
    'Learning': '📚'
}

class Habit(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), default='General')
    goal = db.Column(db.Integer, default=7)
    order = db.Column(db.Integer, default=0)
    completions = db.relationship('Completion', backref='habit', lazy=True, cascade='all, delete-orphan')

class Completion(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    habit_id = db.Column(db.Integer, db.ForeignKey('habit.id'), nullable=False)
    date_completed = db.Column(db.Date, nullable=False)
    note = db.Column(db.String(200), default='')

def get_streak(habit):
    dates = sorted(set(c.date_completed for c in habit.completions), reverse=True)
    if not dates or dates[0] < date.today() - timedelta(days=1):
        return 0
    streak = 0
    expected = dates[0]
    for d in dates:
        if d == expected:
            streak += 1
            expected -= timedelta(days=1)
        else:
            break
    return streak

def get_week_data(habit):
    completion_dates = set(c.date_completed for c in habit.completions)
    today = date.today()
    return [today - timedelta(days=i) for i in range(6, -1, -1)], completion_dates

@app.route('/')
def home():
    habits = Habit.query.order_by(Habit.order).all()
    today = date.today()
    habit_data = []
    for habit in habits:
        completed_today = any(c.date_completed == today for c in habit.completions)
        streak = get_streak(habit)
        week_dates, completion_dates = get_week_data(habit)
        start_of_week = today - timedelta(days=today.weekday())
        completions_this_week = sum(
            1 for c in habit.completions
            if c.date_completed >= start_of_week
        )
        goal_met = completions_this_week >= habit.goal
        habit_data.append({
            'habit': habit,
            'completed_today': completed_today,
            'streak': streak,
            'week_dates': week_dates,
            'completion_dates': completion_dates,
            'icon': CATEGORY_ICONS.get(habit.category, '⭐'),
            'completions_this_week': completions_this_week,
            'goal_met': goal_met
        })
    return render_template('index.html', habit_data=habit_data, today=today, categories=CATEGORIES)

@app.route('/add', methods=['POST'])
def add():
    name = request.form.get('name')
    category = request.form.get('category', 'General')
    goal = int(request.form.get('goal', 7))
    if name:
        db.session.add(Habit(name=name, category=category, goal=goal))
        db.session.commit()
    return redirect(url_for('home'))

@app.route('/complete/<int:habit_id>', methods=['GET', 'POST'])
def complete(habit_id):
    today = date.today()
    habit = Habit.query.get_or_404(habit_id)
    already_done = any(c.date_completed == today for c in habit.completions)
    if not already_done:
        note = request.form.get('note', '')
        db.session.add(Completion(habit_id=habit_id, date_completed=today, note=note))
        db.session.commit()
    return redirect(url_for('home'))

@app.route('/delete/<int:habit_id>')
def delete(habit_id):
    habit = Habit.query.get_or_404(habit_id)
    db.session.delete(habit)
    db.session.commit()
    return redirect(url_for('home'))

@app.route('/edit/<int:habit_id>', methods=['POST'])
def edit(habit_id):
    habit = Habit.query.get_or_404(habit_id)
    new_name = request.form.get('name')
    new_category = request.form.get('category')
    new_goal = request.form.get('goal')
    if new_name:
        habit.name = new_name
    if new_category:
        habit.category = new_category
    if new_goal:
        habit.goal = int(new_goal)
    db.session.commit()
    return redirect(url_for('home'))

@app.route('/stats')
def stats():
    habits = Habit.query.all()
    stats_data = []
    for habit in habits:
        total = len(habit.completions)
        streak = get_streak(habit)
        all_dates = sorted(set(c.date_completed for c in habit.completions))
        best_streak = 0
        current = 0
        for i, d in enumerate(all_dates):
            if i == 0 or d - all_dates[i-1] == timedelta(days=1):
                current += 1
                best_streak = max(best_streak, current)
            else:
                current = 1
        stats_data.append({
            'habit': habit,
            'total': total,
            'streak': streak,
            'best_streak': best_streak,
            'icon': CATEGORY_ICONS.get(habit.category, '⭐')
        })
    return render_template('stats.html', stats_data=stats_data)

@app.route('/calendar')
def calendar():
    habits = Habit.query.all()
    today = date.today()
    year, month = today.year, today.month
    days_in_month = monthrange(year, month)[1]
    calendar_data = []
    for habit in habits:
        completion_days = set(
            c.date_completed.day for c in habit.completions
            if c.date_completed.year == year and c.date_completed.month == month
        )
        calendar_data.append({
            'habit': habit,
            'completion_days': completion_days,
            'icon': CATEGORY_ICONS.get(habit.category, '⭐')
        })
    return render_template('calendar.html', calendar_data=calendar_data, today=today, days_in_month=days_in_month, year=year, month=month)

@app.route('/export')
def export():
    habits = Habit.query.all()
    rows = ['Habit,Category,Date,Note\n']
    for habit in habits:
        for c in sorted(habit.completions, key=lambda x: x.date_completed):
            rows.append(f'{habit.name},{habit.category},{c.date_completed},{c.note}\n')
    return Response(''.join(rows), mimetype='text/csv', headers={'Content-Disposition': 'attachment;filename=habits.csv'})

@app.route('/reorder', methods=['POST'])
def reorder():
    order = request.json.get('order', [])
    for i, habit_id in enumerate(order):
        habit = Habit.query.get(habit_id)
        if habit:
            habit.order = i
    db.session.commit()
    return '', 204

with app.app_context():
    db.create_all()

if __name__ == '__main__':
    app.run(debug=True)

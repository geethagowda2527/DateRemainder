from flask import Flask, render_template, request, redirect, url_for, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_socketio import SocketIO, emit
from flask_cors import CORS
from datetime import datetime
import os

# ------------------ CONFIG ------------------
app = Flask(__name__)
app.config['SECRET_KEY'] = 'supersecretkey'
app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql+psycopg2://postgres:GEEtha@2527@localhost/nexusboard'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
socketio = SocketIO(app, cors_allowed_origins="*")
CORS(app)

login_manager = LoginManager(app)
login_manager.login_view = 'login'


# ------------------ MODELS ------------------
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    date_created = db.Column(db.DateTime, default=datetime.utcnow)


class Board(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    date_created = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)


class BoardCollaborators(db.Model):
    __tablename__ = 'board_collaborators'
    board_id = db.Column(db.Integer, db.ForeignKey('board.id', ondelete='CASCADE'), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), primary_key=True)


class List(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    board_id = db.Column(db.Integer, db.ForeignKey('board.id', ondelete='CASCADE'), nullable=False)


class Card(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    position = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), default='Pending')
    due_date = db.Column(db.DateTime)
    date_created = db.Column(db.DateTime, default=datetime.utcnow)
    list_id = db.Column(db.Integer, db.ForeignKey('list.id', ondelete='CASCADE'), nullable=False)


class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    date_created = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    card_id = db.Column(db.Integer, db.ForeignKey('card.id', ondelete='CASCADE'), nullable=False)


# ------------------ LOGIN HANDLER ------------------
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ------------------ ROUTES ------------------
@app.route('/')
def home():
    return redirect(url_for('dashboard'))


@app.route('/dashboard')
@login_required
def dashboard():
    boards = Board.query.filter_by(user_id=current_user.id).all()
    return render_template('dashboard.html', boards=boards)


@app.route('/board/<int:board_id>')
@login_required
def board_view(board_id):
    board = Board.query.get_or_404(board_id)
    lists = List.query.filter_by(board_id=board.id).all()

    data = []
    for l in lists:
        cards = Card.query.filter_by(list_id=l.id).order_by(Card.position).all()
        data.append({'list': l, 'cards': cards})
    return render_template('board.html', board=board, data=data)


# ------------------ CARD OPERATIONS ------------------
@app.route('/add_card/<int:list_id>', methods=['POST'])
@login_required
def add_card(list_id):
    title = request.form.get('title')
    desc = request.form.get('description')
    due_date = request.form.get('due_date')

    if due_date:
        due_date = datetime.strptime(due_date, "%Y-%m-%d")

    new_card = Card(title=title, description=desc, list_id=list_id, due_date=due_date)
    db.session.add(new_card)
    db.session.commit()
    socketio.emit('update_board', {'action': 'add_card'})
    return redirect(request.referrer)


@app.route('/update_card_status/<int:card_id>', methods=['POST'])
@login_required
def update_card_status(card_id):
    card = Card.query.get(card_id)
    if card:
        card.status = request.json.get('status', card.status)
        db.session.commit()
        socketio.emit('update_board', {'action': 'update_status'})
    return jsonify({'success': True})


@app.route('/delete_card/<int:card_id>', methods=['POST'])
@login_required
def delete_card(card_id):
    card = Card.query.get(card_id)
    if card:
        db.session.delete(card)
        db.session.commit()
        socketio.emit('update_board', {'action': 'delete_card'})
    return jsonify({'success': True})


# ------------------ COMMENTS ------------------
@app.route('/add_comment/<int:card_id>', methods=['POST'])
@login_required
def add_comment(card_id):
    content = request.form.get('content')
    if content:
        new_comment = Comment(content=content, user_id=current_user.id, card_id=card_id)
        db.session.add(new_comment)
        db.session.commit()
        socketio.emit('update_comments', {'card_id': card_id})
    return redirect(request.referrer)


# ------------------ PROGRESS STATS ------------------
@app.route('/board_stats/<int:board_id>')
@login_required
def board_stats(board_id):
    total = Card.query.join(List).filter(List.board_id == board_id).count()
    done = Card.query.join(List).filter(List.board_id == board_id, Card.status == 'Done').count()
    pending = total - done
    return jsonify({'total': total, 'done': done, 'pending': pending})


# ------------------ SOCKET EVENTS ------------------
@socketio.on('connect')
def handle_connect():
    print('🟢 Client connected')


@socketio.on('disconnect')
def handle_disconnect():
    print('🔴 Client disconnected')


# ------------------ RUN APP ------------------
if __name__ == '__main__':
    os.environ['WERKZEUG_RUN_MAIN'] = 'true'

    with app.app_context():
        db.create_all()
        print("✅ Database ready. App running with Lists, Cards, Collaborators, Comments & Stats.")

    try:
        socketio.run(app, debug=True, host='127.0.0.1', port=5000)
    except OSError:
        print("⚠️ Port 5000 busy. Running on 5001 instead.")
        socketio.run(app, debug=True, host='127.0.0.1', port=5001)

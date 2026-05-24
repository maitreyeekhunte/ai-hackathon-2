import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_sqlalchemy import SQLAlchemy

BASE_DIR = os.path.dirname(__file__)
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev-secret-please-change'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(BASE_DIR, 'financeai.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    name = db.Column(db.String(120))
    currency = db.Column(db.String(10), default='USD')
    locale = db.Column(db.String(20), default='en_US')

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    date = db.Column(db.Date, nullable=False)
    merchant = db.Column(db.String(200))
    category = db.Column(db.String(100))
    notes = db.Column(db.Text)
    receipt = db.Column(db.String(256))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Document(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    filename = db.Column(db.String(256), nullable=False)
    doc_type = db.Column(db.String(50))
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)

ALLOWED_EXT = {'png', 'jpg', 'jpeg', 'gif', 'pdf'}

def init_db():
    with app.app_context():
        try:
            db.create_all()
        except Exception as e:
            print('DB init warning:', e)

def current_user():
    uid = session.get('user_id')
    if not uid:
        return None
    return User.query.get(uid)

@app.route('/')
def index():
    user = current_user()
    if not user:
        return redirect(url_for('login'))
    return redirect(url_for('transactions'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form['email'].lower()
        password = request.form['password']
        name = request.form.get('name')
        if User.query.filter_by(email=email).first():
            flash('Email already registered', 'danger')
            return redirect(url_for('register'))
        u = User(email=email, password_hash=generate_password_hash(password), name=name)
        db.session.add(u)
        db.session.commit()
        session['user_id'] = u.id
        flash('Registered and logged in', 'success')
        return redirect(url_for('transactions'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].lower()
        password = request.form['password']
        u = User.query.filter_by(email=email).first()
        if not u or not check_password_hash(u.password_hash, password):
            flash('Invalid credentials', 'danger')
            return redirect(url_for('login'))
        session['user_id'] = u.id
        flash('Logged in', 'success')
        return redirect(url_for('transactions'))
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash('Logged out', 'info')
    return redirect(url_for('login'))

@app.route('/profile', methods=['GET', 'POST'])
def profile():
    user = current_user()
    if not user:
        return redirect(url_for('login'))
    if request.method == 'POST':
        user.name = request.form.get('name')
        user.currency = request.form.get('currency')
        user.locale = request.form.get('locale')
        db.session.commit()
        flash('Profile updated', 'success')
        return redirect(url_for('profile'))
    return render_template('profile.html', user=user)

@app.route('/export')
def export_csv():
    user = current_user()
    if not user:
        return redirect(url_for('login'))
    txns = Transaction.query.filter_by(user_id=user.id).order_by(Transaction.date.asc()).all()
    # build CSV
    from io import StringIO
    import csv
    si = StringIO()
    writer = csv.writer(si)
    writer.writerow(['id','date','merchant','category','amount','notes'])
    for t in txns:
        writer.writerow([t.id, t.date.isoformat(), t.merchant or '', t.category or '', t.amount, t.notes or ''])
    output = si.getvalue()
    return (output, 200, {
        'Content-Type': 'text/csv',
        'Content-Disposition': 'attachment; filename=transactions.csv'
    })

@app.route('/account/delete', methods=['POST'])
def delete_account():
    user = current_user()
    if not user:
        return redirect(url_for('login'))
    # Delete user's transactions and user record; for GDPR-like behavior, immediate deletion
    Transaction.query.filter_by(user_id=user.id).delete()
    User.query.filter_by(id=user.id).delete()
    db.session.commit()
    session.pop('user_id', None)
    flash('Account and data deleted', 'info')
    return redirect(url_for('register'))

@app.route('/transactions')
def transactions():
    user = current_user()
    if not user:
        return redirect(url_for('login'))
    txns = Transaction.query.filter_by(user_id=user.id).order_by(Transaction.date.desc()).all()
    return render_template('transactions.html', transactions=txns, user=user)

@app.route('/transactions/add', methods=['GET', 'POST'])
def add_transaction():
    user = current_user()
    if not user:
        return redirect(url_for('login'))
    if request.method == 'POST':
        amount = float(request.form['amount'])
        date = datetime.strptime(request.form['date'], '%Y-%m-%d').date()
        merchant = request.form.get('merchant')
        category = request.form.get('category')
        notes = request.form.get('notes')
        receipt_file = request.files.get('receipt')
        filename = None
        if receipt_file and receipt_file.filename:
            filename = secure_filename(f"{int(datetime.utcnow().timestamp())}_{receipt_file.filename}")
            ext = filename.rsplit('.', 1)[-1].lower()
            if ext not in ALLOWED_EXT:
                flash('Unsupported file type', 'danger')
                return redirect(url_for('add_transaction'))
            receipt_file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        t = Transaction(user_id=user.id, amount=amount, date=date, merchant=merchant, category=category, notes=notes, receipt=filename)
        db.session.add(t)
        db.session.commit()
        flash('Transaction added', 'success')
        return redirect(url_for('transactions'))
    return render_template('add_transaction.html')

@app.route('/transactions/edit/<int:tx_id>', methods=['GET', 'POST'])
def edit_transaction(tx_id):
    user = current_user()
    if not user:
        return redirect(url_for('login'))
    t = Transaction.query.get_or_404(tx_id)
    if t.user_id != user.id:
        flash('Unauthorized', 'danger')
        return redirect(url_for('transactions'))
    if request.method == 'POST':
        t.amount = float(request.form['amount'])
        t.date = datetime.strptime(request.form['date'], '%Y-%m-%d').date()
        t.merchant = request.form.get('merchant')
        t.category = request.form.get('category')
        t.notes = request.form.get('notes')
        receipt_file = request.files.get('receipt')
        if receipt_file and receipt_file.filename:
            filename = secure_filename(f"{int(datetime.utcnow().timestamp())}_{receipt_file.filename}")
            ext = filename.rsplit('.', 1)[-1].lower()
            if ext not in ALLOWED_EXT:
                flash('Unsupported file type', 'danger')
                return redirect(url_for('edit_transaction', tx_id=tx_id))
            receipt_file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            t.receipt = filename
        db.session.commit()
        flash('Transaction updated', 'success')
        return redirect(url_for('transactions'))
    return render_template('edit_transaction.html', t=t)

@app.route('/uploads/<path:filename>')
def uploads(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/documents')
def documents():
    user = current_user()
    if not user:
        return redirect(url_for('login'))
    docs = Document.query.filter_by(user_id=user.id).order_by(Document.uploaded_at.desc()).all()
    return render_template('documents.html', documents=docs)


@app.route('/documents/upload', methods=['GET', 'POST'])
def upload_document():
    user = current_user()
    if not user:
        return redirect(url_for('login'))
    if request.method == 'POST':
        file = request.files.get('file')
        doc_type = request.form.get('doc_type')
        if not file or not file.filename:
            flash('Please select a file', 'danger')
            return redirect(url_for('upload_document'))
        filename = secure_filename(f"{int(datetime.utcnow().timestamp())}_{file.filename}")
        ext = filename.rsplit('.', 1)[-1].lower()
        if ext not in ALLOWED_EXT:
            flash('Unsupported file type', 'danger')
            return redirect(url_for('upload_document'))
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        d = Document(user_id=user.id, filename=filename, doc_type=doc_type)
        db.session.add(d)
        db.session.commit()
        flash('Document uploaded', 'success')
        return redirect(url_for('documents'))
    return render_template('upload_document.html')

if __name__ == '__main__':
    init_db()
    app.run(debug=True)

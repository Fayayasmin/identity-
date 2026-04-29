from flask import Flask, render_template, request, redirect, session
import sqlite3, random, smtplib, os
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from email.mime.text import MIMEText

app = Flask(__name__)
app.secret_key = "secretkey"

UPLOAD_FOLDER = 'static/uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

EMAIL = "identityecommerce@gmail.com"
APP_PASSWORD = "cisugujynvwnoxfz"

def send_otp(receiver_email, otp):
    try:
        msg = MIMEText(f"Your OTP is: {otp}")
        msg['Subject'] = "OTP Verification — DRESSIFY"
        msg['From'] = EMAIL
        msg['To'] = receiver_email
        server = smtplib.SMTP_SSL('smtp.gmail.com', 465)
        server.login(EMAIL, APP_PASSWORD)
        server.send_message(msg)
        server.quit()
    except Exception as e:
        print("EMAIL ERROR:", e)

def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT,
        email TEXT, password TEXT, role TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS products(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT,
        price INTEGER, image TEXT, category TEXT, seller_id TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS orders(
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, total INTEGER)""")
    conn.commit()
    conn.close()

init_db()

@app.route('/')
def home():
    return render_template("home.html")

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        session['temp'] = {
            "user_id": request.form['user_id'],
            "email":   request.form['email'],
            "password": generate_password_hash(request.form['password']),
            "role":    request.form['role']
        }
        otp = str(random.randint(1000, 9999))
        session['otp'] = otp
        send_otp(request.form['email'], otp)
        return redirect('/verify_register')
    return render_template("register.html")

@app.route('/verify_register', methods=['GET','POST'])
def verify_register():
    if request.method == 'POST':
        if request.form['otp'] == session.get('otp'):
            user = session['temp']
            conn = get_db()
            conn.execute("INSERT INTO users VALUES(NULL,?,?,?,?)",
                (user['user_id'], user['email'], user['password'], user['role']))
            conn.commit()
            conn.close()
            session.clear()
            return redirect('/login')
    return render_template("verify.html")

@app.route('/login', methods=['GET','POST'])
def login():
    error = None
    if request.method == 'POST':
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE user_id=?",
            (request.form['user_id'],)).fetchone()
        conn.close()
        if user and check_password_hash(user['password'], request.form['password']):
            session['user']  = user['user_id']
            session['role']  = user['role']
            session['email'] = user['email']
            otp = str(random.randint(1000, 9999))
            session['otp'] = otp
            send_otp(user['email'], otp)
            return redirect('/verify')
        else:
            error = "Invalid credentials. Please try again."
    return render_template("login.html", error=error)

@app.route('/verify', methods=['GET','POST'])
def verify():
    if request.method == 'POST':
        if request.form['otp'] == session.get('otp'):
            session.pop('otp')
            if session['role'] == "admin":    return redirect('/admin')
            elif session['role'] == "seller": return redirect('/seller')
            else:                             return redirect('/dashboard')
    return render_template("verify.html")

@app.route('/dashboard')
def dashboard():
    if 'user' not in session: return redirect('/login')
    conn = get_db()
    products = conn.execute("SELECT * FROM products").fetchall()
    conn.close()
    return render_template("dashboard.html", products=products)

@app.route('/category/<cat>')
def category(cat):
    if 'user' not in session: return redirect('/login')
    conn = get_db()
    products = conn.execute("SELECT * FROM products WHERE LOWER(category)=?",
        (cat.lower(),)).fetchall()
    conn.close()
    return render_template("category.html", products=products, category=cat)

@app.route('/add_to_cart/<int:pid>')
def add_to_cart(pid):
    if 'user' not in session: return redirect('/login')
    if 'cart' not in session: session['cart'] = []
    session['cart'].append(pid)
    session.modified = True
    return redirect(request.referrer or '/dashboard')

@app.route('/remove_from_cart/<int:pid>')
def remove_from_cart(pid):
    if 'cart' in session and pid in session['cart']:
        session['cart'].remove(pid)
        session.modified = True
    return redirect('/cart')

@app.route('/cart')
def cart():
    if 'user' not in session: return redirect('/login')
    if 'cart' not in session: return render_template("cart.html", products=[], total=0)
    conn = get_db()
    products, total = [], 0
    for pid in session['cart']:
        item = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if item:
            products.append(item)
            total += item["price"]
    conn.close()
    return render_template("cart.html", products=products, total=total)

@app.route('/buy')
def buy():
    if 'user' not in session: return redirect('/login')
    if 'cart' not in session or len(session['cart']) == 0: return redirect('/cart')
    conn = get_db()
    total = 0
    for pid in session['cart']:
        item = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if item: total += item["price"]
    conn.close()
    return render_template("payment.html", total=total)

@app.route('/payment', methods=['POST'])
def payment():
    if 'user' not in session or 'cart' not in session: return redirect('/dashboard')
    conn = get_db()
    total = 0
    for pid in session['cart']:
        item = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if item: total += item["price"]
    conn.execute("INSERT INTO orders (user_id, total) VALUES (?, ?)",
        (session['user'], total))
    conn.commit()
    conn.close()
    session.pop('cart', None)
    return render_template("order_confirm.html", total=total)

@app.route('/orders')
def orders():
    if 'user' not in session: return redirect('/login')
    conn = get_db()
    all_orders = conn.execute("SELECT * FROM orders WHERE user_id=?",
        (session['user'],)).fetchall()
    conn.close()
    return render_template("orders.html", orders=all_orders)

@app.route('/seller')
def seller():
    if 'user' not in session or session.get('role') != 'seller': return redirect('/login')
    conn = get_db()
    products = conn.execute("SELECT * FROM products WHERE seller_id=?",
        (session['user'],)).fetchall()
    conn.close()
    return render_template("seller.html", products=products)

@app.route('/add_product', methods=['POST'])
def add_product():
    if 'user' not in session or session.get('role') != 'seller': return redirect('/login')
    name     = request.form['name']
    price    = request.form['price']
    category = request.form['category']
    file     = request.files['image']
    filename = secure_filename(file.filename)
    file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
    conn = get_db()
    conn.execute("INSERT INTO products (name,price,image,category,seller_id) VALUES(?,?,?,?,?)",
        (name, price, filename, category, session['user']))
    conn.commit()
    conn.close()
    return redirect('/seller')

@app.route('/delete_product/<int:pid>')
def delete_product(pid):
    if 'user' not in session or session.get('role') != 'seller': return redirect('/login')
    conn = get_db()
    conn.execute("DELETE FROM products WHERE id=? AND seller_id=?", (pid, session['user']))
    conn.commit()
    conn.close()
    return redirect('/seller')

@app.route('/admin')
def admin():
    if 'user' not in session or session.get('role') != 'admin': return redirect('/login')
    conn = get_db()
    users       = conn.execute("SELECT * FROM users").fetchall()
    prod_count  = conn.execute("SELECT COUNT(*) as c FROM products").fetchone()['c']
    order_count = conn.execute("SELECT COUNT(*) as c FROM orders").fetchone()['c']
    conn.close()
    return render_template("admin.html", users=users,
                           prod_count=prod_count, order_count=order_count)

@app.route('/delete_user/<int:uid>')
def delete_user(uid):
    if 'user' not in session or session.get('role') != 'admin': return redirect('/login')
    conn = get_db()
    conn.execute("DELETE FROM users WHERE id=?", (uid,))
    conn.commit()
    conn.close()
    return redirect('/admin')

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

if __name__ == "__main__":
    app.run(debug=True)
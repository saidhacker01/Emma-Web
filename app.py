import os
import uuid
import logging
from datetime import datetime
from functools import wraps
from flask import Flask, render_template_string, request, redirect, url_for, session, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# -------------------------------------------------------------------------
# 1. SIEM LOG TIZIMI VA AVTOMATIK MUDOFAA SOZLAMALARI
# -------------------------------------------------------------------------
class SecurityFormatter(logging.Formatter):
    def format(self, record):
        if not hasattr(record, 'client_ip'):
            try:
                record.client_ip = request.remote_addr if request else '127.0.0.1'
            except RuntimeError:
                record.client_ip = 'SYSTEM'
        return super().format(record)

log_handler = logging.FileHandler("security_audit.log")
console_handler = logging.StreamHandler()
log_formatter = logging.Formatter('%(asctime)s [%(levelname)s] IP: %(client_ip)s - %(message)s')

log_handler.setFormatter(SecurityFormatter(log_formatter._fmt))
console_handler.setFormatter(SecurityFormatter(log_formatter._fmt))

logger = logging.getLogger("SecureApp")
logger.setLevel(logging.INFO)
logger.addHandler(log_handler)
logger.addHandler(console_handler)

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', os.urandom(32).hex())

# Yuklanadigan rasmlar uchun xavfsiz xotira sozlamalari
UPLOAD_FOLDER = 'static/uploads/'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024  # Maksimal 2MB (DDoS/DoS fayl hujumidan himoya)

# static/uploads papkasini Termuxda avtomatik ochish
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# Brute-force va Advanced Scanners blokeri (Rate Limiting)
def rate_limit(limit_seconds=1):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            now = datetime.now().timestamp()
            last_request = session.get('_last_request_time', 0)
            if now - last_request < limit_seconds:
                logger.warning(f"TAHDID: Tezkor so'rovlar oqimi (Anti-DDoS). Yo'nalish: {request.path}")
                return "Too Many Requests. Tizim xavfsizlik yuzasidan so'rovni chekladi.", 429
            session['_last_request_time'] = now
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# Fayl formatini tekshirish (Upload Injection Mudofaasi)
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# Broken Access Control (RBAC) himoya dekoratori
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('is_admin') or session.get('admin_user') != "emma":
            logger.critical(f"RUXSATSIZ ADMIN PANELGA URINISH! IP: {request.remote_addr}")
            abort(403)
        return f(*args, **kwargs)
    return decorated_function

# -------------------------------------------------------------------------
# 2. STRATEGIK SOXTA MA'LUMOTLAR BAZASI (Memory DB)
# -------------------------------------------------------------------------
ADMIN_USERNAME = "emma"
ADMIN_PASSWORD_HASH = generate_password_hash("watson")

# Kengaytirilgan mahsulotlar to'plami (Kategoriyalangan)
PRODUCTS = {
    # Zargarlik buyumlari
    str(uuid.uuid4()): {"name": "Emma Diamond Premium Uzuk", "price": "12,500", "category": "zargarlik", "image": "https://images.unsplash.com/photo-1605100804763-247f67b3557e?w=500", "desc": "Eksklyuziv oltin uzuk, chinakam olijanoblik timsoli."},
    str(uuid.uuid4()): {"name": "Qirolicha Zumrad Shoda", "price": "24,000", "category": "zargarlik", "image": "https://images.unsplash.com/photo-1599643478518-a784e5dc4c8f?w=500", "desc": "Tabiiy zumrad toshlaridan tayyorlangan dabdabali marjon."},
    str(uuid.uuid4()): {"name": "Safir Ko'zli Kumush Bilakuzuk", "price": "7,800", "category": "zargarlik", "image": "https://images.unsplash.com/photo-1611591437281-460bfbe1220a?w=500", "desc": "To'q ko'k safir toshlari bilan bezatilgan premium kumush san'at asari."},
    
    # Atirlar
    str(uuid.uuid4()): {"name": "Watson Royal Perfume (Limited)", "price": "3,200", "category": "atirlar", "image": "https://images.unsplash.com/photo-1541643600914-78b084683601?w=500", "desc": "Premium darajadagi, o'ziga rom etuvchi fransuz ifori."},
    str(uuid.uuid4()): {"name": "Elixir d'Amour Watson", "price": "4,500", "category": "atirlar", "image": "https://images.unsplash.com/photo-1594035910387-fea47794261f?w=500", "desc": "Ehtirosli va sirli kechalarga mos keluvchi sharqona atir."},
    
    # Bo'yoqlar (Kosmetika)
    str(uuid.uuid4()): {"name": "Matte Crimson Watson Lip-Kit", "price": "450", "category": "boyoqlar", "image": "https://images.unsplash.com/photo-1586495777744-4413f21062fa?w=500", "desc": "Emma Watson uslubidagi ideal lab bo'yog'i va kontur to'plami."},
    str(uuid.uuid4()): {"name": "Glow Luxury Palitra", "price": "890", "category": "boyoqlar", "image": "https://images.unsplash.com/photo-1522335789203-aabd1fc54bc9?w=500", "desc": "Yuz uchun professional tonal va yorqinlik beruvchi premium palitra."},
    
    # Kiyimlar
    str(uuid.uuid4()): {"name": "Gala Silk Black Dress", "price": "15,000", "category": "kiyimlar", "image": "https://images.unsplash.com/photo-1566174053879-31528523f8ae?w=500", "desc": "Haqiqiy ipakdan tikilgan, qizil yo'lakchaga mos dabdabali oqshom ko'ylagi."},
    str(uuid.uuid4()): {"name": "Cashmere Royal Palto", "price": "6,200", "category": "kiyimlar", "image": "https://images.unsplash.com/photo-1539571696357-5a69c17a67c6?w=500", "desc": "Eng yumshoq kashmirdan tayyorlangan, oliy tabaqa vakillari uchun qishki palto."}
}

USERS_DB = {}  
ORDERS_DB = [] 

# -------------------------------------------------------------------------
# 3. ADVANCED GLOBAL SECURITY HEADERS (OWASP Top 10 Defence)
# -------------------------------------------------------------------------
@app.after_request
def add_security_headers(response):
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Content-Security-Policy'] = "default-src 'self' https://cdn.jsdelivr.net https://images.unsplash.com; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://images.unsplash.com;"
    return response

# -------------------------------------------------------------------------
# 4. LUXURY INTERFEYS DIZAYNI (RESPONSIVE HAMBURGER NAVIGATION)
# -------------------------------------------------------------------------
BASE_LAYOUT = """
<!DOCTYPE html>
<html lang="uz">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Emma Watson For Life | Ultra Premium Store</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body { background-color: #050505; color: #f5f5f5; font-family: 'Times New Roman', Times, serif; }
        .navbar { background-color: #0c0c0c !important; border-bottom: 2px solid #d4af37; box-shadow: 0 4px 25px rgba(212,175,55,0.2); }
        .navbar-brand { color: #d4af37 !important; font-weight: bold; letter-spacing: 2px; font-size: 22px; }
        .nav-link { color: #cccccc !important; font-size: 16px; margin-right: 15px; transition: 0.3s; }
        .nav-link:hover, .nav-link.active { color: #d4af37 !important; }
        .cyber-card { background: #0f0f0f; border: 1px solid #1a1a1a; border-radius: 16px; transition: all 0.4s ease; overflow: hidden; }
        .cyber-card:hover { border-color: #d4af37; transform: translateY(-5px); box-shadow: 0 12px 30px rgba(212, 175, 55, 0.3); }
        .btn-premium { background: linear-gradient(135deg, #d4af37 0%, #b38f1d 100%); color: #000; font-weight: bold; border: none; border-radius: 8px; transition: 0.3s; }
        .btn-premium:hover { background: linear-gradient(135deg, #b38f1d 0%, #d4af37 100%); color: #000; box-shadow: 0 0 15px rgba(212,175,55,0.5); }
        .emma-hero { max-width: 100%; height: 460px; object-fit: cover; border-radius: 24px; border: 2px solid #d4af37; box-shadow: 0 0 40px rgba(212,175,55,0.3); }
        .footer { border-top: 1px solid #111; padding: 40px; text-align: center; color: #555; margin-top: 100px; font-size: 13px; }
        .form-control { background-color: #121212 !important; border: 1px solid #252525 !important; color: #fff !important; }
        .form-control:focus { border-color: #d4af37 !important; box-shadow: 0 0 10px rgba(212,175,55,0.3) !important; }
        .profile-avatar { width: 120px; height: 120px; object-fit: cover; border-radius: 50%; border: 2px solid #d4af37; }
    </style>
</head>
<body>

    <nav class="navbar navbar-expand-lg navbar-dark sticky-top">
        <div class="container">
            <a class="navbar-brand" href="/">💎 EMMA CO.</a>
            <button class="navbar-toggler border-warning" type="button" data-bs-toggle="collapse" data-bs-target="#navbarContent">
                <span class="navbar-toggler-icon"></span>
            </button>
            <div class="collapse navbar-collapse" id="navbarContent">
                <ul class="navbar-nav me-auto mb-2 mb-lg-0 mt-2 mt-lg-0">
                    <li class="nav-item"><a class="nav-link" href="/">Bosh Sahifa</a></li>
                    <li class="nav-item"><a class="nav-link" href="/category/zargarlik">Zargarlik Buyumlari</a></li>
                    <li class="nav-item"><a class="nav-link" href="/category/atirlar">Atirlar</a></li>
                    <li class="nav-item"><a class="nav-link" href="/category/boyoqlar">Bo'yoqlar</a></li>
                    <li class="nav-item"><a class="nav-link" href="/category/kiyimlar">Kiyimlar</a></li>
                    <li class="nav-item"><a class="nav-link text-info" href="/dashboard">Shaxsiy Kabinet 👤</a></li>
                </ul>
                <div class="d-flex align-items-center mt-3 mt-lg-0">
                    {% if session.get('is_admin') %}
                        <a href="/admin-panel" class="btn btn-warning btn-sm me-2 fw-bold text-black">Admin panel</a>
                    {% endif %}
                    {% if session.get('user') or session.get('is_admin') %}
                        <a href="/logout" class="btn btn-outline-danger btn-sm me-3">Chiqish</a>
                    {% else %}
                        <a href="/login" class="btn btn-outline-warning btn-sm me-3">Kirish</a>
                    {% endif %}
                    <a href="/cart" class="btn btn-premium btn-sm position-relative px-3">
                        Savat 🛒
                        <span class="position-absolute top-0 start-100 translate-middle badge rounded-pill bg-danger">
                            {{ session.get('cart', {})|length }}
                        </span>
                    </a>
                </div>
            </div>
        </div>
    </nav>

    <div class="container mt-5">
        {% block content %}{% endblock %}
    </div>

    <div class="footer">
        <p style="letter-spacing: 3px; font-weight: bold; color: #333;">ZERO-DAY MUDOFAA ARXITEKTURASI V5.0</p>
        <p style="color: #d4af37; font-weight: bold; font-size: 16px; letter-spacing: 1px;">Bu sayt Emma Watson uchun yaratildi. ❤️</p>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>
"""

# -------------------------------------------------------------------------
# 5. STRATEGIK ROUTE'LAR VA BIZNES LOGIKA
# -------------------------------------------------------------------------

@app.route('/')
def index():
    search_query = request.args.get('search', '').strip()
    filtered_products = PRODUCTS
    
    if search_query:
        clean_query = search_query.replace("<", "&lt;").replace(">", "&gt;")
        filtered_products = {k: v for k, v in PRODUCTS.items() if clean_query.lower() in v['name'].lower()}
        logger.info(f"Xavfsiz qidiruv: {clean_query}")

    content = """
    <div class="text-center my-4">
        <img src="https://images.unsplash.com/photo-1544005313-94ddf0286df2?w=600" class="emma-hero mb-4" alt="Emma Watson">
        <h1 class="display-4" style="color: #d4af37; font-weight: bold; letter-spacing: 2px;">Emma Watson For Live</h1>
        <p class="lead text-muted" style="font-style: italic; font-size: 19px;">Premium zargarlik buyumlari, kiyimlar va go'zallik kolleksiyasi</p>
    </div>

    <div class="row my-5">
        <div class="col-md-6 mx-auto">
            <form action="/" method="GET" class="d-flex">
                <input type="text" name="search" class="form-control me-2" placeholder="Imperiyadan qidirish..." required autocomplete="off">
                <button type="submit" class="btn btn-premium px-4">Qidirish</button>
            </form>
        </div>
    </div>

    <h3 class="text-warning mb-4 border-bottom border-secondary pb-2">Barcha Maxsulotlar</h3>
    <div class="row">
        {% for id, prod in products.items() %}
        <div class="col-md-4 mb-4">
            <div class="card cyber-card p-3 h-100 d-flex flex-column">
                <img src="{{ prod.image }}" class="card-img-top rounded" style="height: 250px; object-fit: cover;">
                <div class="card-body d-flex flex-column px-1">
                    <h5 class="card-title text-warning" style="font-size: 19px;">{{ prod.name }}</h5>
                    <p class="card-text text-muted small mt-2">{{ prod.desc }}</p>
                    <h3 class="mt-auto text-success" style="font-family: monospace;">${{ prod.price }}</h3>
                    <form action="/add-to-cart/{{ id }}" method="POST" class="mt-3">
                        <button type="submit" class="btn btn-premium w-100 py-2">Savatchaga qo'shish</button>
                    </form>
                </div>
            </div>
        </div>
        {% endfor %}
    </div>
    """
    return render_template_string(BASE_LAYOUT.replace("{% block content %}{% endblock %}", content), products=filtered_products)

@app.route('/category/<string:cat_name>')
def category_view(cat_name):
    # Kategoriyalar bo'yicha saralash
    filtered = {k: v for k, v in PRODUCTS.items() if v['category'] == cat_name}
    content = f"""
    <h2 class="text-warning mb-4 border-bottom border-secondary pb-2 text-capitalize">{cat_name} Kolleksiyasi</h2>
    <div class="row">
        {{% for id, prod in products.items() %}}
        <div class="col-md-4 mb-4">
            <div class="card cyber-card p-3 h-100 d-flex flex-column">
                <img src="{{{{ prod.image }}}}" class="card-img-top rounded" style="height: 250px; object-fit: cover;">
                <div class="card-body d-flex flex-column px-1">
                    <h5 class="card-title text-warning">{{{{ prod.name }}}}</h5>
                    <p class="card-text text-muted small mt-2">{{{{ prod.desc }}}}</p>
                    <h3 class="mt-auto text-success">${{{{ prod.price }}}}</h3>
                    <form action="/add-to-cart/{{{{ id }}}}" method="POST" class="mt-3">
                        <button type="submit" class="btn btn-premium w-100 py-2">Savatchaga qo'shish</button>
                    </form>
                </div>
            </div>
        </div>
        {{% else %}}
        <p class="text-muted">Bu kategoriyada mahsulot topilmadi.</p>
        {{% endfor %}}
    </div>
    """
    return render_template_string(BASE_LAYOUT.replace("{% block content %}{% endblock %}", content), products=filtered)

@app.route('/add-to-cart/<string:prod_id>', methods=['POST'])
@rate_limit(0.2)
def add_to_cart(prod_id):
    if prod_id not in PRODUCTS:
        logger.warning(f"IDOR Urinishi! Noto'g'ri mahsulot UUID: {prod_id}")
        abort(404)
        
    if 'cart' not in session:
        session['cart'] = {}
    cart = session['cart']
    
    # Biznes mantiq limiti: Maksimal 3 dona
    if cart.get(prod_id, 0) >= 3:
        return redirect(url_for('cart_view'))
        
    cart[prod_id] = cart.get(prod_id, 0) + 1
    session['cart'] = cart
    session.modified = True
    return redirect(url_for('index'))

@app.route('/cart')
def cart_view():
    cart = session.get('cart', {})
    cart_items = []
    for pid, qty in cart.items():
        if pid in PRODUCTS:
            item = PRODUCTS[pid].copy()
            item['qty'] = qty
            item['id'] = pid
            cart_items.append(item)
            
    content = """
    <h2 class="text-warning mb-4">Savat</h2>
    {% if not items %}
        <p class="text-muted">Savat bo'sh.</p>
    {% else %}
        <div class="row">
            <div class="col-md-8">
                {% for item in items %}
                <div class="d-flex align-items-center bg-dark p-3 mb-3 rounded border border-secondary justify-content-between">
                    <div>
                        <h5 class="text-warning m-0">{{ item.name }}</h5>
                        <small class="text-muted">Soni: {{ item.qty }} / Maks 3 ta</small>
                    </div>
                    <h4 class="text-success m-0">${{ item.price }}</h4>
                </div>
                {% endfor %}
            </div>
            <div class="col-md-4">
                <div class="card bg-dark p-4 border border-warning rounded">
                    <h4 class="text-warning mb-3">Rasmiylashtirish</h4>
                    <form action="/checkout" method="POST">
                        <div class="mb-3">
                            <label class="form-label small text-muted">Yetkazib berish shahri:</label>
                            <input type="text" name="city" class="form-control" required placeholder="Masalan: Toshkent">
                        </div>
                        <button type="submit" class="btn btn-premium w-100 py-2">Xavfsiz Buyurtma</button>
                    </form>
                </div>
            </div>
        </div>
    {% endif %}
    """
    return render_template_string(BASE_LAYOUT.replace("{% block content %}{% endblock %}", content), items=cart_items)

@app.route('/checkout', methods=['POST'])
@rate_limit(2)
def checkout():
    city = request.form.get('city', '').strip().replace("<", "&lt;")
    cart = session.get('cart', {})
    if not cart or not city:
        return redirect(url_for('index'))
        
    ORDERS_DB.append({
        "user": session.get('user', 'Mehmon'),
        "city": city,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    })
    session.pop('cart', None)
    
    content = f"""
    <div class="card bg-dark border-success text-center p-5 my-5 mx-auto col-md-8">
        <h2 class="text-success">🎉 Buyurtma qabul qilindi!</h2>
        <p class="text-muted mt-3">Shahar: <b class="text-white">{city}</b>. Mahsulotlar tez orada yuboriladi.</p>
        <a href="/" class="btn btn-premium mt-4 px-5">Do'konga qaytish</a>
    </div>
    """
    return render_template_string(BASE_LAYOUT.replace("{% block content %}{% endblock %}", content))

# -------------------------------------------------------------------------
# 6. SHAXSIY KABINET VA ANTI-UPLOAD INJECTION TIZIMI
# -------------------------------------------------------------------------
@app.route('/dashboard', methods=['GET', 'POST'])
@rate_limit(1)
def dashboard():
    if not session.get('user'):
        return redirect(url_for('login'))
        
    email = session['user']
    user_data = USERS_DB[email]
    
    if request.method == 'POST':
        # Nickname o'zgartirish + XSS filtri
        new_nick = request.form.get('nickname', '').strip().replace("<", "&lt;").replace(">", "&gt;")
        if new_nick:
            user_data['nickname'] = new_nick
            
        # Rasm yuklash filtratsiyasi (Anti-Upload Injection & Zero-Day)
        if 'avatar' in request.files:
            file = request.files['avatar']
            if file and file.filename != '' and allowed_file(file.filename):
                # Filename butunlay xavfsiz tasodifiy UUID'ga o'zgartiriladi
                file_ext = file.filename.rsplit('.', 1)[1].lower()
                secure_name = f"{str(uuid.uuid4())}.{file_ext}"
                
                # Faylni saqlash
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], secure_name)
                file.save(file_path)
                
                # Bazada rasm yo'lini yangilash
                user_data['avatar'] = f"/{file_path}"
                logger.info(f"Foydalanuvchi {email} yangi profil rasm yukladi. Tizim nomi: {secure_name}")
                
        USERS_DB[email] = user_data
        logger.info(f"Foydalanuvchi {email} profilini yangiladi.")
        return redirect(url_for('dashboard'))
        
    content = """
    <div class="row">
        <div class="col-md-5 mx-auto card cyber-card p-4 text-center">
            <h3 class="text-warning mb-4">Shaxsiy Kabinet 👤</h3>
            <img src="{{ data.avatar }}" class="profile-avatar mb-3" alt="Avatar">
            <h4>Sizning Email: <span class="text-muted">{{ email }}</span></h4>
            <h4>Taxallusingiz: <span class="text-success">{{ data.nickname }}</span></h4>
            <hr class="border-secondary my-4">
            
            <form method="POST" enctype="multipart/form-data" class="text-start">
                <div class="mb-3">
                    <label class="form-label text-muted">Yangi Taxallus (Nickname):</label>
                    <input type="text" name="nickname" class="form-control" placeholder="Yangi nom kiriting">
                </div>
                <div class="mb-3">
                    <label class="form-label text-muted">Profil rasmini o'zgartirish (Max 2MB, faqat rasmlar):</label>
                    <input type="file" name="avatar" class="form-control">
                </div>
                <button type="submit" class="btn btn-premium w-100 py-2">Ma'lumotlarni Yangilash</button>
            </form>
        </div>
    </div>
    """
    return render_template_string(BASE_LAYOUT.replace("{% block content %}{% endblock %}", content), email=email, data=user_data)

# -------------------------------------------------------------------------
# 7. AUTHENTICATION TIZIMI (Session Fixation & Salted Hash)
# -------------------------------------------------------------------------
@app.route('/login', methods=['GET', 'POST'])
@rate_limit(2)
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().replace("<", "&lt;")
        password = request.form.get('password', '').strip()
        
        # Admin kirishi
        if email == ADMIN_USERNAME and check_password_hash(ADMIN_PASSWORD_HASH, password):
            session.clear()  # Session Fixation mudofaasi
            session['is_admin'] = True
            session['admin_user'] = ADMIN_USERNAME
            logger.info("Admin tizimga kirdi.")
            return redirect(url_for('admin_dashboard'))
            
        # Foydalanuvchi kirishi
        if email in USERS_DB and check_password_hash(USERS_DB[email]['password_hash'], password):
            session.clear()
            session['user'] = email
            session['user_id'] = USERS_DB[email]['user_id']
            logger.info(f"Foydalanuvchi tizimga kirdi: {email}")
            return redirect(url_for('dashboard'))
            
        # Akkaunt yaratish
        if email and password and email != ADMIN_USERNAME:
            session.clear()
            USERS_DB[email] = {
                "password_hash": generate_password_hash(password),
                "user_id": str(uuid.uuid4()),
                "nickname": email.split('@')[0],
                "avatar": "https://images.unsplash.com/photo-1535713875002-d1d0cf377fde?w=200" # Standart avatar
            }
            session['user'] = email
            session['user_id'] = USERS_DB[email]['user_id']
            logger.info(f"Yangi xavfsiz profil yaratildi: {email}")
            return redirect(url_for('dashboard'))
            
        return "Xato oqim.", 401
        
    content = """
    <div class="row">
        <div class="col-md-4 mx-auto my-5 card cyber-card p-4">
            <h3 class="text-center text-warning mb-4">Kirish / Ro'yxatdan o'tish</h3>
            <form method="POST">
                <div class="mb-3">
                    <label class="form-label text-muted">Email yoki Username:</label>
                    <input type="text" name="email" class="form-control" required autocomplete="off">
                </div>
                <div class="mb-3">
                    <label class="form-label text-muted">Parol:</label>
                    <input type="password" name="password" class="form-control" required>
                </div>
                <button type="submit" class="btn btn-premium w-100 py-2 mt-3">Xavfsiz Tizimga Kirish</button>
            </form>
        </div>
    </div>
    """
    return render_template_string(BASE_LAYOUT.replace("{% block content %}{% endblock %}", content))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# -------------------------------------------------------------------------
# 8. CENTRAL SECURE ADMIN PANEL (SIEM & Auditing Dashboard)
# -------------------------------------------------------------------------
@app.route('/admin-panel')
@admin_required
def admin_dashboard():
    log_data = []
    if os.path.exists("security_audit.log"):
        with open("security_audit.log", "r") as f:
            log_data = f.readlines()[-25:]
            
    content = """
    <h2 class="text-warning mb-4">👑 Markaziy Xavfsizlik & SIEM Paneli</h2>
    <div class="row">
        <div class="col-md-6 mb-4">
            <div class="card bg-dark text-white p-3 border-secondary h-100">
                <h5 class="text-warning border-bottom border-secondary pb-2">Kelgan Buyurtmalar</h5>
                <table class="table table-dark table-hover mt-3">
                    <thead><tr><th>User</th><th>Shahar</th><th>Vaqt</th></tr></thead>
                    <tbody>
                        {% for order in orders %}
                        <tr><td>{{ order.user }}</td><td>{{ order.city }}</td><td class="text-muted">{{ order.time }}</td></tr>
                        {% else %}
                        <tr><td colspan="3" class="text-muted text-center py-4">Buyurtmalar mavjud emas.</td></tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>
        <div class="col-md-6 mb-4">
            <div class="card bg-dark text-white p-3 border-danger h-100">
                <h5 class="text-danger border-bottom border-danger pb-2">Hujum & Skaner Tahlil Loglari (Anti Zero-Day)</h5>
                <div class="bg-black p-3 rounded mt-3" style="font-family: monospace; font-size: 11px; max-height: 280px; overflow-y: auto; color: #00ff00;">
                    {% for log in logs %}
                        <p class="mb-1">>>> {{ log.strip() }}</p>
                    {% endfor %}
                </div>
            </div>
        </div>
    </div>
    """
    return render_template_string(BASE_LAYOUT.replace("{% block content %}{% endblock %}", content), orders=ORDERS_DB, logs=log_data)

# Skaner tuzoqlari (Honeypots)
@app.route('/admin.php')
@app.route('/wp-admin')
@app.route('/.env')
def honeypot():
    logger.critical(f"TAHDID_ALARM: Skaner bot aniqlandi va bloklandi! Target: {request.path} | UA: {request.headers.get('User-Agent')}")
    return "Xavfsizlik devori (WAF) sizni blokladi.", 403

@app.errorhandler(404)
def page_not_found(e):
    return "Resurs topilmadi yoki xavfsizlik cheklovi o'rnatilgan.", 404

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)

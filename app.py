import os
import sqlite3
from datetime import datetime
from functools import wraps
from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "biteflow-food-secret-2026")
DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "food_ordering.db")

ORDER_STAGES = ["Order Placed", "Preparing", "Out for Delivery", "Delivered"]

DEFAULT_REST_IMG = "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?auto=format&fit=crop&w=900&q=80"
DEFAULT_FOOD_IMG = "https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=700&q=80"


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'customer',
            phone TEXT,
            address TEXT
        );

        CREATE TABLE IF NOT EXISTS restaurants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            cuisine TEXT NOT NULL,
            location TEXT NOT NULL,
            rating REAL NOT NULL DEFAULT 4.5,
            delivery_time TEXT NOT NULL DEFAULT '30-40 mins',
            tagline TEXT,
            image_url TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS menu_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            restaurant_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            is_veg INTEGER NOT NULL DEFAULT 1,
            description TEXT,
            image_url TEXT NOT NULL,
            is_available INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY (restaurant_id) REFERENCES restaurants (id)
        );

        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_code TEXT UNIQUE NOT NULL,
            user_id INTEGER NOT NULL,
            restaurant_id INTEGER NOT NULL,
            total_amount REAL NOT NULL,
            delivery_address TEXT NOT NULL,
            payment_method TEXT NOT NULL,
            payment_status TEXT NOT NULL DEFAULT 'Paid',
            status TEXT NOT NULL DEFAULT 'Order Placed',
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (restaurant_id) REFERENCES restaurants (id)
        );

        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            menu_item_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders (id)
        );
        """
    )

    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        db.execute(
            "INSERT INTO users (name, email, password_hash, role, phone, address) VALUES (?, ?, ?, ?, ?, ?)",
            ("Restaurant Admin", "admin@biteflow.com", generate_password_hash("admin123"), "admin", "9876543210", "Banjara Hills, Hyderabad"),
        )
        db.execute(
            "INSERT INTO users (name, email, password_hash, role, phone, address) VALUES (?, ?, ?, ?, ?, ?)",
            ("Rahul Sharma", "rahul@example.com", generate_password_hash("pass123"), "customer", "9123456780", "Flat 302, Madhapur, Hyderabad"),
        )

    if db.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0] == 0:
        restaurants_seed = [
            (
                "Spice Route Kitchen",
                "North Indian & Biryani",
                "Madhapur, Hyderabad",
                4.7,
                "25-35 mins",
                "Authentic dum biryanis & rich gravies",
                "https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=900&q=80",
            ),
            (
                "Urban Crust Pizzeria",
                "Italian & Fast Food",
                "Gachibowli, Hyderabad",
                4.5,
                "30-40 mins",
                "Wood-fired sourdough pizzas & sides",
                "https://images.unsplash.com/photo-1555396273-367ea4eb4db5?auto=format&fit=crop&w=900&q=80",
            ),
            (
                "South Tiffin Express",
                "South Indian",
                "Kukatpally, Hyderabad",
                4.6,
                "20-30 mins",
                "Crispy dosas, filter coffee & fresh chutneys",
                "https://images.unsplash.com/photo-1630383249896-424e482df921?auto=format&fit=crop&w=900&q=80",
            ),
        ]
        db.executemany(
            "INSERT INTO restaurants (name, cuisine, location, rating, delivery_time, tagline, image_url) VALUES (?, ?, ?, ?, ?, ?, ?)",
            restaurants_seed,
        )

        menu_seed = [
            (1, "Hyderabadi Chicken Dum Biryani", "Main Course", 280.0, 0, "Slow-cooked basmati rice with aromatic spices & raita", "https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=700&q=80", 1),
            (1, "Paneer Tikka Masala", "Main Course", 240.0, 1, "Chargrilled cottage cheese cubes in creamy tomato gravy", "https://images.unsplash.com/photo-1631452180519-c014fe946bc7?auto=format&fit=crop&w=700&q=80", 1),
            (1, "Butter Garlic Naan (2 pcs)", "Breads", 90.0, 1, "Tandoor-baked flatbread brushed with garlic butter", "https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=700&q=80", 1),
            (1, "Double Ka Meetha", "Desserts", 110.0, 1, "Traditional Hyderabadi bread pudding with dry fruits", "https://images.unsplash.com/photo-1551024601-bec78aea704b?auto=format&fit=crop&w=700&q=80", 1),
            (2, "Margherita Farmhouse Pizza", "Pizzas", 320.0, 1, "Fresh mozzarella, basil, bell peppers & olives", "https://images.unsplash.com/photo-1574071318508-1cdbab80d002?auto=format&fit=crop&w=700&q=80", 1),
            (2, "Peri-Peri Chicken Supreme", "Pizzas", 380.0, 0, "Spicy peri-peri chicken, jalapenos & extra cheese", "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=700&q=80", 1),
            (2, "Cheesy Garlic Breadsticks", "Sides", 140.0, 1, "Baked breadsticks served with marinara dip", "https://images.unsplash.com/photo-1619535860434-ba1d8fa12536?auto=format&fit=crop&w=700&q=80", 1),
            (3, "Ghee Roast Masala Dosa", "Tiffins", 120.0, 1, "Golden crispy crepe roasted in pure ghee with potato masala", "https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=700&q=80", 1),
            (3, "Idli Vada Combo", "Tiffins", 95.0, 1, "2 steamed idlis + 1 crispy medu vada with sambar", "https://images.unsplash.com/photo-1589301760014-d929f3979dbc?auto=format&fit=crop&w=700&q=80", 1),
            (3, "Filter Kaapi", "Beverages", 55.0, 1, "Traditional South Indian frothy decoction coffee", "https://images.unsplash.com/photo-1514432324607-a09d9b4aefdd?auto=format&fit=crop&w=700&q=80", 1),
        ]
        db.executemany(
            "INSERT INTO menu_items (restaurant_id, name, category, price, is_veg, description, image_url, is_available) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            menu_seed,
        )

    db.commit()
    db.close()


init_db()


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get("role") != "admin":
            flash("Restaurant Admin access required.", "danger")
            return redirect(url_for("index"))
        return f(*args, **kwargs)
    return decorated


@app.context_processor
def inject_globals():
    cart = session.get("cart", {})
    cart_count = sum(cart.values())
    return {
        "current_user_name": session.get("user_name"),
        "current_role": session.get("role"),
        "cart_count": cart_count,
        "order_stages": ORDER_STAGES,
        "default_rest_img": DEFAULT_REST_IMG,
        "default_food_img": DEFAULT_FOOD_IMG,
    }


@app.route("/")
def index():
    db = get_db()
    q = request.args.get("q", "").strip()
    if q:
        restaurants = db.execute(
            "SELECT * FROM restaurants WHERE name LIKE ? OR cuisine LIKE ? OR location LIKE ?",
            (f"%{q}%", f"%{q}%", f"%{q}%"),
        ).fetchall()
    else:
        restaurants = db.execute("SELECT * FROM restaurants ORDER BY rating DESC").fetchall()
    return render_template("index.html", restaurants=restaurants, q=q)


@app.route("/restaurant/<int:rest_id>")
def restaurant_menu(rest_id):
    db = get_db()
    restaurant = db.execute("SELECT * FROM restaurants WHERE id = ?", (rest_id,)).fetchone()
    if not restaurant:
        flash("Restaurant not found.", "danger")
        return redirect(url_for("index"))
    veg_only = request.args.get("veg") == "1"
    if veg_only:
        items = db.execute(
            "SELECT * FROM menu_items WHERE restaurant_id = ? AND is_veg = 1 ORDER BY category, name",
            (rest_id,),
        ).fetchall()
    else:
        items = db.execute(
            "SELECT * FROM menu_items WHERE restaurant_id = ? ORDER BY category, name",
            (rest_id,),
        ).fetchall()
    return render_template("menu.html", restaurant=restaurant, items=items, veg_only=veg_only)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 4:
            flash("Please fill all required fields (min 4-char password).", "danger")
            return render_template("register.html")
        db = get_db()
        try:
            cur = db.execute(
                "INSERT INTO users (name, email, password_hash, role, phone, address) VALUES (?, ?, ?, 'customer', ?, ?)",
                (name, email, generate_password_hash(password), phone, address),
            )
            db.commit()
            session["user_id"] = cur.lastrowid
            session["user_name"] = name
            session["role"] = "customer"
            flash(f"Welcome to BiteFlow, {name}!", "success")
            return redirect(url_for("index"))
        except sqlite3.IntegrityError:
            flash("Email already registered.", "danger")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["role"] = user["role"]
            flash(f"Logged in as {user['name']}.", "success")
            return redirect(url_for("admin_dashboard" if user["role"] == "admin" else "index"))
        flash("Invalid email or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out.", "info")
    return redirect(url_for("index"))


@app.route("/cart/add/<int:item_id>", methods=["POST"])
def add_to_cart(item_id):
    db = get_db()
    item = db.execute("SELECT * FROM menu_items WHERE id = ? AND is_available = 1", (item_id,)).fetchone()
    if not item:
        flash("Item unavailable.", "danger")
        return redirect(request.referrer or url_for("index"))

    cart = session.get("cart", {})
    cart_rest_id = session.get("cart_rest_id")
    if cart and cart_rest_id and cart_rest_id != item["restaurant_id"]:
        cart = {}
        flash("Cart cleared because you switched restaurants.", "info")

    session["cart_rest_id"] = item["restaurant_id"]
    key = str(item_id)
    cart[key] = cart.get(key, 0) + 1
    session["cart"] = cart
    flash(f"Added {item['name']} to cart.", "success")
    return redirect(request.referrer or url_for("restaurant_menu", rest_id=item["restaurant_id"]))


@app.route("/cart/update/<int:item_id>", methods=["POST"])
def update_cart(item_id):
    action = request.form.get("action")
    cart = session.get("cart", {})
    key = str(item_id)
    if key in cart:
        if action == "inc":
            cart[key] += 1
        elif action == "dec":
            cart[key] -= 1
            if cart[key] <= 0:
                del cart[key]
        elif action == "remove":
            del cart[key]
    if not cart:
        session.pop("cart_rest_id", None)
    session["cart"] = cart
    return redirect(url_for("cart"))


@app.route("/cart")
def cart():
    db = get_db()
    cart_data = session.get("cart", {})
    items = []
    subtotal = 0.0
    restaurant = None
    if cart_data:
        rest_id = session.get("cart_rest_id")
        restaurant = db.execute("SELECT * FROM restaurants WHERE id = ?", (rest_id,)).fetchone()
        for item_id_str, qty in cart_data.items():
            row = db.execute("SELECT * FROM menu_items WHERE id = ?", (int(item_id_str),)).fetchone()
            if row:
                line_total = round(row["price"] * qty, 2)
                subtotal += line_total
                items.append({"item": row, "qty": qty, "line_total": line_total})
    delivery_fee = 35.0 if items else 0.0
    grand_total = round(subtotal + delivery_fee, 2)
    user = None
    if "user_id" in session:
        user = db.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    return render_template(
        "cart.html", items=items, restaurant=restaurant,
        subtotal=subtotal, delivery_fee=delivery_fee, grand_total=grand_total, user=user
    )


@app.route("/checkout", methods=["POST"])
@login_required
def checkout():
    db = get_db()
    cart_data = session.get("cart", {})
    rest_id = session.get("cart_rest_id")
    if not cart_data or not rest_id:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("index"))

    address = request.form.get("delivery_address", "").strip()
    payment_method = request.form.get("payment_method", "UPI")
    if not address:
        flash("Please enter a delivery address.", "danger")
        return redirect(url_for("cart"))

    subtotal = 0.0
    line_items = []
    for item_id_str, qty in cart_data.items():
        row = db.execute("SELECT * FROM menu_items WHERE id = ?", (int(item_id_str),)).fetchone()
        if row:
            subtotal += row["price"] * qty
            line_items.append((row["id"], row["name"], qty, row["price"]))

    grand_total = round(subtotal + 35.0, 2)
    order_code = f"BF-{datetime.now().strftime('%H%M%S')}-{session['user_id']}"
    pay_status = "Cash on Delivery" if payment_method == "COD" else f"Paid via {payment_method}"

    cur = db.execute(
        """
        INSERT INTO orders (order_code, user_id, restaurant_id, total_amount, delivery_address, payment_method, payment_status, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'Order Placed', ?)
        """,
        (order_code, session["user_id"], rest_id, grand_total, address, payment_method, pay_status, datetime.now().strftime("%Y-%m-%d %H:%M")),
    )
    order_id = cur.lastrowid
    for mid, mname, qty, price in line_items:
        db.execute(
            "INSERT INTO order_items (order_id, menu_item_id, item_name, quantity, unit_price) VALUES (?, ?, ?, ?, ?)",
            (order_id, mid, mname, qty, price),
        )
    db.commit()

    session.pop("cart", None)
    session.pop("cart_rest_id", None)
    flash(f"Order {order_code} placed successfully!", "success")
    return redirect(url_for("my_orders"))


@app.route("/orders")
@login_required
def my_orders():
    db = get_db()
    orders = db.execute(
        """
        SELECT o.*, r.name AS restaurant_name, r.image_url AS restaurant_image
        FROM orders o JOIN restaurants r ON o.restaurant_id = r.id
        WHERE o.user_id = ? ORDER BY o.id DESC
        """,
        (session["user_id"],),
    ).fetchall()
    order_details = []
    for o in orders:
        line_items = db.execute(
            """
            SELECT oi.*, m.image_url, m.is_veg
            FROM order_items oi
            LEFT JOIN menu_items m ON oi.menu_item_id = m.id
            WHERE oi.order_id = ?
            """,
            (o["id"],),
        ).fetchall()
        stage_idx = ORDER_STAGES.index(o["status"]) if o["status"] in ORDER_STAGES else 0
        order_details.append({"order": o, "line_items": line_items, "stage_idx": stage_idx})
    return render_template("orders.html", order_details=order_details)


@app.route("/admin")
@admin_required
def admin_dashboard():
    db = get_db()
    restaurants = db.execute("SELECT * FROM restaurants ORDER BY id").fetchall()
    menu_items = db.execute(
        """
        SELECT m.*, r.name AS restaurant_name
        FROM menu_items m JOIN restaurants r ON m.restaurant_id = r.id
        ORDER BY r.id, m.id DESC
        """
    ).fetchall()
    orders = db.execute(
        """
        SELECT o.*, r.name AS restaurant_name, u.name AS customer_name
        FROM orders o
        JOIN restaurants r ON o.restaurant_id = r.id
        JOIN users u ON o.user_id = u.id
        ORDER BY o.id DESC
        """
    ).fetchall()
    return render_template("admin.html", restaurants=restaurants, menu_items=menu_items, orders=orders)


@app.route("/admin/restaurant/add", methods=["POST"])
@admin_required
def add_restaurant():
    name = request.form.get("name", "").strip()
    cuisine = request.form.get("cuisine", "").strip()
    location = request.form.get("location", "").strip()
    delivery_time = request.form.get("delivery_time", "30-40 mins").strip()
    tagline = request.form.get("tagline", "").strip()
    image_url = request.form.get("image_url", "").strip() or DEFAULT_REST_IMG
    if name and cuisine and location:
        db = get_db()
        db.execute(
            "INSERT INTO restaurants (name, cuisine, location, rating, delivery_time, tagline, image_url) VALUES (?, ?, ?, 4.5, ?, ?, ?)",
            (name, cuisine, location, delivery_time, tagline, image_url),
        )
        db.commit()
        flash(f"Restaurant '{name}' added.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/menu/add", methods=["POST"])
@admin_required
def add_menu_item():
    rest_id = request.form.get("restaurant_id")
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "Main Course").strip()
    price = float(request.form.get("price", 0) or 0)
    is_veg = 1 if request.form.get("is_veg") == "1" else 0
    description = request.form.get("description", "").strip()
    image_url = request.form.get("image_url", "").strip() or DEFAULT_FOOD_IMG
    if rest_id and name and price > 0:
        db = get_db()
        db.execute(
            "INSERT INTO menu_items (restaurant_id, name, category, price, is_veg, description, image_url, is_available) VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
            (rest_id, name, category, price, is_veg, description, image_url),
        )
        db.commit()
        flash(f"Menu item '{name}' added.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/menu/toggle/<int:item_id>", methods=["POST"])
@admin_required
def toggle_menu_item(item_id):
    db = get_db()
    db.execute("UPDATE menu_items SET is_available = CASE WHEN is_available = 1 THEN 0 ELSE 1 END WHERE id = ?", (item_id,))
    db.commit()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/order/status/<int:order_id>", methods=["POST"])
@admin_required
def update_order_status(order_id):
    new_status = request.form.get("status")
    if new_status in ORDER_STAGES:
        db = get_db()
        db.execute("UPDATE orders SET status = ? WHERE id = ?", (new_status, order_id))
        db.commit()
        flash(f"Order #{order_id} updated to '{new_status}'.", "success")
    return redirect(url_for("admin_dashboard"))


if __name__ == "__main__":
    app.run(debug=True)

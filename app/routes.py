from flask import (
    Blueprint, render_template, request, redirect,
    url_for, session, flash
)
from config.database import get_db_connection
from urllib.parse import quote, urlsplit
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import secrets
import os

main = Blueprint("main", __name__)

WHATSAPP_NUMBER = "254700000000"

ADMIN_EMAIL = os.getenv(
    "ADMIN_EMAIL",
    "kiprutoabel09@gmail.com"
).strip().lower()

ADMIN_INITIAL_PASSWORD = os.getenv(
    "ADMIN_INITIAL_PASSWORD",
    "Kipruto@254"
)


# =========================================================
# ADMIN SECURITY
# =========================================================

def admin_required(function):
    @wraps(function)
    def decorated_function(*args, **kwargs):
        if not session.get("admin_logged_in"):
            flash("Please log in to access the management system.", "error")
            return redirect(url_for("main.admin_login"))

        return function(*args, **kwargs)

    return decorated_function


@main.before_app_request
def protect_admin_routes():
    endpoint = request.endpoint

    if not endpoint:
        return None

    # Customer-facing storefront endpoints.
    # Visiting any of these automatically ends the admin session.
    customer_endpoints = {
        "main.index",
        "main.select_branch",
        "main.shop",
        "main.add_to_cart",
        "main.cart",
        "main.update_cart",
        "main.remove_from_cart",
        "main.checkout"
    }

    if endpoint in customer_endpoints:
        # Remove management login details only.
        # Preserve the customer's cart, branch selection
        # and other storefront session information.
        session.pop("admin_logged_in", None)
        session.pop("admin_id", None)
        session.pop("admin_name", None)
        session.pop("admin_email", None)

        return None

    # Protect all management routes.
    if endpoint.startswith("main.admin_"):
        if endpoint == "main.admin_login":
            return None

        if not session.get("admin_logged_in"):
            return redirect(url_for("main.admin_login"))

    return None


# =========================================================
# INITIAL DATABASE SETUP
# =========================================================

def initialize_demo_data():
    db = get_db_connection()

    if not db:
        return

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("SELECT COUNT(*) AS total FROM products")
        product_count = cursor.fetchone()["total"]

        if product_count == 0:
            sample_products = [
                ("Fresh Tomatoes", "Fresh farm-grown tomatoes.", 120, "Kg", 150),
                ("Irish Potatoes", "Quality fresh potatoes.", 90, "Kg", 200),
                ("Fresh Onions", "Fresh farm onions.", 150, "Kg", 100),
                ("Green Capsicum", "Fresh green capsicum.", 180, "Kg", 80),
                ("Fresh Carrots", "Fresh crunchy carrots.", 100, "Kg", 120),
                ("Dry Maize", "Quality dry maize grains.", 75, "Kg", 500),
                ("Fresh Avocados", "Naturally grown avocados.", 15, "Piece", 300),
                ("Fresh Bananas", "Sweet ripe bananas.", 100, "Kg", 100)
            ]

            for name, description, price, unit, stock in sample_products:
                cursor.execute("""
                    INSERT INTO products
                    (product_name, product_description, price, unit,
                     stock_quantity, status, featured)
                    VALUES (%s, %s, %s, %s, %s, 'Active', 1)
                """, (name, description, price, unit, stock))

            db.commit()

        cursor.execute("""
            INSERT INTO branch_inventory
                (branch_id, product_id, stock_quantity)
            SELECT b.branch_id, p.product_id, p.stock_quantity
            FROM branches b
            CROSS JOIN products p
            WHERE NOT EXISTS (
                SELECT 1
                FROM branch_inventory bi
                WHERE bi.branch_id = b.branch_id
                AND bi.product_id = p.product_id
            )
        """)

        db.commit()

        cursor.execute("SELECT COUNT(*) AS total FROM admins")
        admin_count = cursor.fetchone()["total"]

        if admin_count == 0:
            cursor.execute("""
                INSERT INTO admins
                    (full_name, email, password_hash)
                VALUES (%s, %s, %s)
            """, (
                "System Administrator",
                ADMIN_EMAIL,
                generate_password_hash(ADMIN_INITIAL_PASSWORD)
            ))

            db.commit()
            print("Initial AGRI MART administrator created.")

    except Exception as error:
        db.rollback()
        print("Demo data setup error:", error)

    finally:
        cursor.close()
        db.close()


# =========================================================
# CUSTOMER SHOPPING HELPERS
# =========================================================

def get_cart():
    return session.get("cart", {})


def get_cart_details(branch_id):
    cart = get_cart()
    items = []
    total = 0

    if not cart:
        return items, total

    db = get_db_connection()

    if not db:
        return items, total

    cursor = db.cursor(dictionary=True)

    try:
        for product_id, quantity in cart.items():
            cursor.execute("""
                SELECT p.product_id, p.product_name,
                       p.product_description, p.price, p.unit,
                       bi.stock_quantity
                FROM products p
                JOIN branch_inventory bi
                    ON p.product_id = bi.product_id
                WHERE p.product_id = %s
                  AND bi.branch_id = %s
                  AND p.status = 'Active'
            """, (product_id, branch_id))

            product = cursor.fetchone()

            if product:
                quantity = int(quantity)
                product["quantity"] = quantity
                product["subtotal"] = float(product["price"]) * quantity

                items.append(product)
                total += product["subtotal"]

    finally:
        cursor.close()
        db.close()

    return items, total


# =========================================================
# CUSTOMER STOREFRONT
# =========================================================

@main.route("/")
def index():
    db = get_db_connection()

    if not db:
        return "Database connection failed. Check your database settings."

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT branch_id, branch_name, location
            FROM branches
            WHERE status = 'Active'
            ORDER BY branch_name
        """)
        branches = cursor.fetchall()

        branch_id = session.get("branch_id")

        if not branch_id and branches:
            branch_id = branches[0]["branch_id"]
            session["branch_id"] = branch_id

        cursor.execute("""
            SELECT p.*, bi.stock_quantity
            FROM products p
            JOIN branch_inventory bi
                ON p.product_id = bi.product_id
            WHERE p.status = 'Active'
              AND bi.branch_id = %s
            ORDER BY p.featured DESC, p.product_name
        """, (branch_id,))

        products = cursor.fetchall()

        cursor.execute("""
            SELECT branch_name
            FROM branches
            WHERE branch_id = %s
        """, (branch_id,))

        selected_branch = cursor.fetchone()

        cart_count = sum(int(q) for q in get_cart().values())

        return render_template(
            "customer/index.html",
            branches=branches,
            products=products,
            selected_branch=selected_branch,
            selected_branch_id=branch_id,
            cart_count=cart_count
        )

    finally:
        cursor.close()
        db.close()


@main.route("/select-branch/<int:branch_id>")
def select_branch(branch_id):
    db = get_db_connection()

    if not db:
        return redirect(url_for("main.index"))

    cursor = db.cursor()

    try:
        cursor.execute("""
            SELECT branch_id
            FROM branches
            WHERE branch_id = %s AND status = 'Active'
        """, (branch_id,))

        branch = cursor.fetchone()

        if branch:
            session["branch_id"] = branch_id
            session["cart"] = {}

    finally:
        cursor.close()
        db.close()

    return redirect(url_for("main.index"))


@main.route("/shop")
def shop():
    return redirect(url_for("main.index"))


@main.route("/add-to-cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):
    """
    Add a product to the customer's cart without taking
    the customer away from the current shopping page.
    """

    def return_to_shopping():
        referrer = request.referrer

        if referrer:
            parsed = urlsplit(referrer)

            # Only redirect to pages on this same application.
            if parsed.netloc == request.host:
                return redirect(referrer)

        return redirect(url_for("main.index"))

    branch_id = session.get("branch_id")

    if not branch_id:
        return return_to_shopping()

    quantity = request.form.get("quantity", 1, type=int)

    if quantity < 1:
        flash("Please enter a valid quantity.", "error")
        return return_to_shopping()

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return return_to_shopping()

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT bi.stock_quantity, p.product_name
            FROM branch_inventory bi
            JOIN products p ON p.product_id = bi.product_id
            WHERE bi.product_id = %s
              AND bi.branch_id = %s
              AND p.status = 'Active'
        """, (product_id, branch_id))

        product = cursor.fetchone()

        if not product:
            flash("Product is unavailable at this store.", "error")
            return return_to_shopping()

        cart = get_cart()

        current_quantity = int(cart.get(str(product_id), 0))
        new_quantity = current_quantity + quantity

        if new_quantity > float(product["stock_quantity"]):
            flash("Requested quantity exceeds available stock.", "error")
        else:
            cart[str(product_id)] = new_quantity
            session["cart"] = cart

            flash(
                f"{product['product_name']} added to cart.",
                "success"
            )

    finally:
        cursor.close()
        db.close()

    return return_to_shopping()


@main.route("/cart")
def cart():
    branch_id = session.get("branch_id")

    if not branch_id:
        return redirect(url_for("main.index"))

    items, total = get_cart_details(branch_id)

    return render_template(
        "customer/cart.html",
        items=items,
        total=total,
        cart_count=sum(int(q) for q in get_cart().values())
    )


@main.route("/update-cart/<int:product_id>", methods=["POST"])
def update_cart(product_id):
    quantity = request.form.get("quantity", 1, type=int)
    branch_id = session.get("branch_id")

    if quantity < 1:
        flash("Invalid quantity.", "error")
        return redirect(url_for("main.cart"))

    db = get_db_connection()

    if not db:
        return redirect(url_for("main.cart"))

    cursor = db.cursor()

    try:
        cursor.execute("""
            SELECT stock_quantity
            FROM branch_inventory
            WHERE product_id = %s AND branch_id = %s
        """, (product_id, branch_id))

        product = cursor.fetchone()

        if product and quantity <= float(product[0]):
            cart = get_cart()
            cart[str(product_id)] = quantity
            session["cart"] = cart
        else:
            flash("Requested quantity is unavailable.", "error")

    finally:
        cursor.close()
        db.close()

    return redirect(url_for("main.cart"))


@main.route("/remove-from-cart/<int:product_id>")
def remove_from_cart(product_id):
    cart = get_cart()
    cart.pop(str(product_id), None)
    session["cart"] = cart

    return redirect(url_for("main.cart"))
@main.route("/checkout", methods=["GET", "POST"])
def checkout():
    branch_id = session.get("branch_id")

    if not branch_id:
        return redirect(url_for("main.index"))

    items, total = get_cart_details(branch_id)

    if not items:
        flash("Your shopping cart is empty.", "error")
        return redirect(url_for("main.cart"))

    db = get_db_connection()

    if not db:
        return "Database connection failed."

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT branch_name, location
            FROM branches
            WHERE branch_id = %s
        """, (branch_id,))

        selected_branch = cursor.fetchone()

    finally:
        cursor.close()
        db.close()

    if request.method == "GET":
        return render_template(
            "customer/checkout.html",
            items=items,
            total=total,
            selected_branch=selected_branch
        )

    customer_name = request.form.get("customer_name", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    location = request.form.get("location", "").strip()

    if not customer_name or not phone or not location:
        flash("Please complete all required fields.", "error")
        return redirect(url_for("main.checkout"))

    db = get_db_connection()

    if not db:
        return "Database connection failed."

    cursor = db.cursor(dictionary=True)

    try:
        db.start_transaction()

        verified_items = []
        verified_total = 0

        # Verify products and stock availability.
        for item in items:
            cursor.execute("""
                SELECT p.product_id, p.product_name, p.price, p.unit,
                       bi.stock_quantity
                FROM products p
                JOIN branch_inventory bi
                    ON p.product_id = bi.product_id
                WHERE p.product_id = %s
                  AND bi.branch_id = %s
                  AND p.status = 'Active'
                FOR UPDATE
            """, (item["product_id"], branch_id))

            product = cursor.fetchone()

            if not product:
                raise ValueError("A selected product is unavailable.")

            if item["quantity"] > float(product["stock_quantity"]):
                raise ValueError(
                    f"Insufficient stock for {product['product_name']}."
                )

            product["quantity"] = item["quantity"]
            product["subtotal"] = (
                float(product["price"]) * item["quantity"]
            )

            verified_items.append(product)
            verified_total += product["subtotal"]

        # Generate customer ID.
        cursor.execute("""
            SELECT NEXTVAL(customer_id_seq) AS customer_id
        """)

        customer_id = cursor.fetchone()["customer_id"]

        # Save customer.
        cursor.execute("""
            INSERT INTO customers
                (customer_id, customer_name, phone, email, delivery_location)
            VALUES (%s, %s, %s, %s, %s)
        """, (
            customer_id,
            customer_name,
            phone,
            email or None,
            location
        ))

        # Generate order ID.
        cursor.execute("""
            SELECT NEXTVAL(order_id_seq) AS order_id
        """)

        order_id = cursor.fetchone()["order_id"]

        order_number = (
            "AGM-" + datetime.now().strftime("%Y%m%d%H%M%S")
            + "-" + secrets.token_hex(2).upper()
        )

        # Save order with explicitly generated ID.
        cursor.execute("""
            INSERT INTO orders
                (order_id, order_number, customer_id, branch_id,
                 total_amount, order_status, whatsapp_status)
            VALUES (%s, %s, %s, %s, %s, 'Pending', 'Not Sent')
        """, (
            order_id,
            order_number,
            customer_id,
            branch_id,
            verified_total
        ))

        # Save order items with explicitly generated IDs.
        for item in verified_items:

            cursor.execute("""
                SELECT NEXTVAL(order_item_id_seq) AS order_item_id
            """)

            order_item_id = cursor.fetchone()["order_item_id"]

            cursor.execute("""
                INSERT INTO order_items
                    (order_item_id, order_id, product_id,
                     quantity, unit_price, subtotal)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                order_item_id,
                order_id,
                item["product_id"],
                item["quantity"],
                item["price"],
                item["subtotal"]
            ))

            # Deduct stock only after successful order-item insertion.
            cursor.execute("""
                UPDATE branch_inventory
                SET stock_quantity = stock_quantity - %s
                WHERE product_id = %s AND branch_id = %s
            """, (
                item["quantity"],
                item["product_id"],
                branch_id
            ))

        db.commit()

        # Prepare WhatsApp order message.
        message = (
            f"NEW AGRI MART ORDER\n"
            f"Order: {order_number}\n"
            f"Store: {selected_branch['branch_name']}\n"
            f"Customer: {customer_name}\n"
            f"Phone: {phone}\n"
            f"Delivery: {location}\n\n"
            f"ORDER DETAILS:\n"
        )

        for item in verified_items:
            message += (
                f"{item['product_name']} - {item['quantity']} "
                f"{item['unit']} - KSh {item['subtotal']:.2f}\n"
            )

        message += f"\nTOTAL: KSh {verified_total:.2f}"

        whatsapp_url = (
            f"https://wa.me/{WHATSAPP_NUMBER}?text={quote(message)}"
        )

        session["cart"] = {}

        return render_template(
            "customer/order_success.html",
            order_number=order_number,
            whatsapp_url=whatsapp_url,
            selected_branch=selected_branch
        )

    except Exception as error:
        db.rollback()
        flash(str(error), "error")
        return redirect(url_for("main.checkout"))

    finally:
        cursor.close()
        db.close()
    if request.method == "GET":
        return render_template(
            "customer/checkout.html",
            items=items,
            total=total,
            selected_branch=selected_branch
        )

    customer_name = request.form.get("customer_name", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    location = request.form.get("location", "").strip()

    if not customer_name or not phone or not location:
        flash("Please complete all required fields.", "error")
        return redirect(url_for("main.checkout"))

    db = get_db_connection()

    if not db:
        return "Database connection failed."

    cursor = db.cursor(dictionary=True)

    try:
        db.start_transaction()

        verified_items = []
        verified_total = 0

        for item in items:
            cursor.execute("""
                SELECT p.product_id, p.product_name, p.price, p.unit,
                       bi.stock_quantity
                FROM products p
                JOIN branch_inventory bi
                    ON p.product_id = bi.product_id
                WHERE p.product_id = %s
                  AND bi.branch_id = %s
                  AND p.status = 'Active'
                FOR UPDATE
            """, (item["product_id"], branch_id))

            product = cursor.fetchone()

            if not product:
                raise ValueError("A selected product is unavailable.")

            if item["quantity"] > float(product["stock_quantity"]):
                raise ValueError(
                    f"Insufficient stock for {product['product_name']}."
                )

            product["quantity"] = item["quantity"]
            product["subtotal"] = float(product["price"]) * item["quantity"]

            verified_items.append(product)
            verified_total += product["subtotal"]
        # Generate a unique customer ID using the TiDB sequence.
        cursor.execute("""
            SELECT NEXTVAL(customer_id_seq) AS customer_id
        """)

        customer_id = cursor.fetchone()["customer_id"]

        # Save the customer using the generated ID.
        cursor.execute("""
            INSERT INTO customers
                (customer_id, customer_name, phone, email, delivery_location)
            VALUES (%s, %s, %s, %s, %s)
        """, (
            customer_id,
            customer_name,
            phone,
            email or None,
            location
        ))

        order_number = (
            "AGM-" + datetime.now().strftime("%Y%m%d%H%M%S")
            + "-" + secrets.token_hex(2).upper()
        )

        cursor.execute("""
            INSERT INTO orders
                (order_number, customer_id, branch_id,
                 total_amount, order_status, whatsapp_status)
            VALUES (%s, %s, %s, %s, 'Pending', 'Not Sent')
        """, (order_number, customer_id, branch_id, verified_total))

        order_id = cursor.lastrowid

        for item in verified_items:
            cursor.execute("""
                INSERT INTO order_items
                    (order_id, product_id, quantity, unit_price, subtotal)
                VALUES (%s, %s, %s, %s, %s)
            """, (
                order_id,
                item["product_id"],
                item["quantity"],
                item["price"],
                item["subtotal"]
            ))

            cursor.execute("""
                UPDATE branch_inventory
                SET stock_quantity = stock_quantity - %s
                WHERE product_id = %s AND branch_id = %s
            """, (item["quantity"], item["product_id"], branch_id))

        db.commit()

        message = (
            f"NEW AGRI MART ORDER\n"
            f"Order: {order_number}\n"
            f"Store: {selected_branch['branch_name']}\n"
            f"Customer: {customer_name}\n"
            f"Phone: {phone}\n"
            f"Delivery: {location}\n\n"
            f"ORDER DETAILS:\n"
        )

        for item in verified_items:
            message += (
                f"{item['product_name']} - {item['quantity']} "
                f"{item['unit']} - KSh {item['subtotal']:.2f}\n"
            )

        message += f"\nTOTAL: KSh {verified_total:.2f}"

        whatsapp_url = (
            f"https://wa.me/{WHATSAPP_NUMBER}?text={quote(message)}"
        )

        session["cart"] = {}

        return render_template(
            "customer/order_success.html",
            order_number=order_number,
            whatsapp_url=whatsapp_url,
            selected_branch=selected_branch
        )

    except Exception as error:
        db.rollback()
        flash(str(error), "error")
        return redirect(url_for("main.checkout"))

    finally:
        cursor.close()
        db.close()


# =========================================================
# ADMIN LOGIN
# =========================================================

@main.route("/admin/login", methods=["GET", "POST"])
def admin_login():

    if session.get("admin_logged_in"):
        return redirect(url_for("main.admin_dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Enter your email address and password.", "error")
            return redirect(url_for("main.admin_login"))

        db = get_db_connection()

        if not db:
            flash("Database connection failed.", "error")
            return redirect(url_for("main.admin_login"))

        cursor = db.cursor(dictionary=True)

        try:
            cursor.execute("""
                SELECT admin_id, full_name, email, password_hash
                FROM admins
                WHERE email = %s
                LIMIT 1
            """, (email,))

            admin = cursor.fetchone()

            if admin and check_password_hash(
                admin["password_hash"], password
            ):
                session.clear()

                session["admin_logged_in"] = True
                session["admin_id"] = admin["admin_id"]
                session["admin_name"] = admin["full_name"]
                session["admin_email"] = admin["email"]
                session.permanent = True

                flash("Welcome back to AGRI MART Management.", "success")

                return redirect(url_for("main.admin_dashboard"))

            flash("Invalid email address or password.", "error")

        except Exception as error:
            print("Admin login error:", error)
            flash("Unable to process your login. Please try again.", "error")

        finally:
            cursor.close()
            db.close()

    return render_template("admin/login.html")


# =========================================================
# ADMIN DASHBOARD
# =========================================================

@main.route("/admin/dashboard")
@admin_required
def admin_dashboard():

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return render_template(
            "admin/dashboard.html",
            total_orders=0,
            pending_orders=0,
            completed_orders=0,
            cancelled_orders=0,
            total_sales=0,
            total_products=0,
            total_branches=0,
            total_customers=0,
            latest_orders=[],
            branch_performance=[]
        )

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                COUNT(*) AS total_orders,
                COALESCE(SUM(
                    CASE WHEN order_status = 'Pending'
                    THEN 1 ELSE 0 END
                ), 0) AS pending_orders,
                COALESCE(SUM(
                    CASE WHEN order_status = 'Completed'
                    THEN 1 ELSE 0 END
                ), 0) AS completed_orders,
                COALESCE(SUM(
                    CASE WHEN order_status = 'Cancelled'
                    THEN 1 ELSE 0 END
                ), 0) AS cancelled_orders,
                COALESCE(SUM(
                    CASE WHEN order_status != 'Cancelled'
                    THEN total_amount ELSE 0 END
                ), 0) AS total_sales
            FROM orders
        """)

        stats = cursor.fetchone() or {}

        cursor.execute("""
            SELECT COUNT(*) AS total_products
            FROM products
            WHERE status = 'Active'
        """)
        total_products = cursor.fetchone()["total_products"]

        cursor.execute("""
            SELECT COUNT(*) AS total_branches
            FROM branches
            WHERE status = 'Active'
        """)
        total_branches = cursor.fetchone()["total_branches"]

        cursor.execute("""
            SELECT COUNT(*) AS total_customers
            FROM customers
        """)
        total_customers = cursor.fetchone()["total_customers"]

        cursor.execute("""
            SELECT
                o.order_id, o.order_number, o.order_date,
                o.total_amount, o.order_status,
                c.customer_name, c.phone, b.branch_name
            FROM orders o
            LEFT JOIN customers c ON o.customer_id = c.customer_id
            LEFT JOIN branches b ON o.branch_id = b.branch_id
            ORDER BY o.order_date DESC
            LIMIT 8
        """)
        latest_orders = cursor.fetchall()

        cursor.execute("""
            SELECT
                b.branch_id,
                b.branch_name,
                COUNT(o.order_id) AS total_orders,
                COALESCE(SUM(
                    CASE WHEN o.order_status != 'Cancelled'
                    THEN o.total_amount ELSE 0 END
                ), 0) AS total_sales
            FROM branches b
            LEFT JOIN orders o ON b.branch_id = o.branch_id
            WHERE b.status = 'Active'
            GROUP BY b.branch_id, b.branch_name
            ORDER BY total_sales DESC, b.branch_name ASC
        """)
        branch_performance = cursor.fetchall()

        return render_template(
            "admin/dashboard.html",
            total_orders=stats.get("total_orders", 0),
            pending_orders=stats.get("pending_orders", 0),
            completed_orders=stats.get("completed_orders", 0),
            cancelled_orders=stats.get("cancelled_orders", 0),
            total_sales=stats.get("total_sales", 0),
            total_products=total_products,
            total_branches=total_branches,
            total_customers=total_customers,
            latest_orders=latest_orders,
            branch_performance=branch_performance
        )

    except Exception as error:
        print("Admin dashboard error:", error)
        flash("Unable to load dashboard statistics.", "error")

        return render_template(
            "admin/dashboard.html",
            total_orders=0,
            pending_orders=0,
            completed_orders=0,
            cancelled_orders=0,
            total_sales=0,
            total_products=0,
            total_branches=0,
            total_customers=0,
            latest_orders=[],
            branch_performance=[]
        )

    finally:
        cursor.close()
        db.close()


# =========================================================
# ADMIN ORDERS MANAGEMENT
# =========================================================

@main.route("/admin/orders")
@admin_required
def admin_orders():

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return redirect(url_for("main.admin_dashboard"))

    cursor = db.cursor(dictionary=True)

    try:
        status_filter = request.args.get("status", "").strip()
        search = request.args.get("search", "").strip()

        query = """
            SELECT
                o.order_id,
                o.order_number,
                o.order_date,
                o.total_amount,
                o.order_status,
                o.whatsapp_status,
                c.customer_name,
                c.phone,
                c.email,
                c.delivery_location,
                b.branch_name
            FROM orders o
            LEFT JOIN customers c ON o.customer_id = c.customer_id
            LEFT JOIN branches b ON o.branch_id = b.branch_id
            WHERE 1=1
        """

        params = []

        if status_filter in (
            "Pending", "Confirmed", "Processing",
            "Completed", "Cancelled"
        ):
            query += " AND o.order_status = %s"
            params.append(status_filter)

        if search:
            query += """
                AND (
                    o.order_number LIKE %s
                    OR c.customer_name LIKE %s
                    OR c.phone LIKE %s
                )
            """
            term = f"%{search}%"
            params.extend([term, term, term])

        query += " ORDER BY o.order_date DESC"

        cursor.execute(query, tuple(params))
        orders = cursor.fetchall()

        cursor.execute("""
            SELECT
                COUNT(*) AS total_orders,
                SUM(order_status = 'Pending') AS pending_orders,
                SUM(order_status = 'Confirmed') AS confirmed_orders,
                SUM(order_status = 'Processing') AS processing_orders,
                SUM(order_status = 'Completed') AS completed_orders,
                SUM(order_status = 'Cancelled') AS cancelled_orders
            FROM orders
        """)

        order_stats = cursor.fetchone() or {}

        return render_template(
            "admin/orders.html",
            orders=orders,
            order_stats=order_stats,
            status_filter=status_filter,
            search=search
        )

    except Exception as error:
        print("Orders page error:", error)
        flash("Unable to load orders.", "error")
        return redirect(url_for("main.admin_dashboard"))

    finally:
        cursor.close()
        db.close()


@main.route("/admin/orders/<int:order_id>")
@admin_required
def admin_order_details(order_id):

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return redirect(url_for("main.admin_orders"))

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                o.*,
                c.customer_name,
                c.phone,
                c.email,
                c.delivery_location,
                b.branch_name
            FROM orders o
            LEFT JOIN customers c ON o.customer_id = c.customer_id
            LEFT JOIN branches b ON o.branch_id = b.branch_id
            WHERE o.order_id = %s
        """, (order_id,))

        order = cursor.fetchone()

        if not order:
            flash("Order not found.", "error")
            return redirect(url_for("main.admin_orders"))

        cursor.execute("""
            SELECT
                oi.order_item_id,
                oi.quantity,
                oi.unit_price,
                oi.subtotal,
                p.product_name,
                p.unit
            FROM order_items oi
            LEFT JOIN products p ON oi.product_id = p.product_id
            WHERE oi.order_id = %s
        """, (order_id,))

        items = cursor.fetchall()

        return render_template(
            "admin/order_details.html",
            order=order,
            items=items
        )

    except Exception as error:
        print("Order details error:", error)
        flash("Unable to load order details.", "error")
        return redirect(url_for("main.admin_orders"))

    finally:
        cursor.close()
        db.close()


@main.route(
    "/admin/orders/<int:order_id>/status",
    methods=["POST"]
)
@admin_required
def admin_update_order_status(order_id):

    new_status = request.form.get("order_status", "").strip()

    allowed_statuses = (
        "Pending", "Confirmed", "Processing",
        "Completed", "Cancelled"
    )

    if new_status not in allowed_statuses:
        flash("Invalid order status.", "error")
        return redirect(url_for("main.admin_orders"))

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return redirect(url_for("main.admin_orders"))

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT order_id, order_status
            FROM orders
            WHERE order_id = %s
            FOR UPDATE
        """, (order_id,))

        order = cursor.fetchone()

        if not order:
            flash("Order not found.", "error")
            return redirect(url_for("main.admin_orders"))

        old_status = order["order_status"]

        if old_status == "Cancelled" and new_status != "Cancelled":
            flash(
                "A cancelled order cannot be reopened automatically. "
                "Please handle any stock adjustment separately.",
                "error"
            )
            return redirect(url_for(
                "main.admin_order_details",
                order_id=order_id
            ))

        cursor.execute("""
            UPDATE orders
            SET order_status = %s
            WHERE order_id = %s
        """, (new_status, order_id))

        db.commit()

        flash("Order status updated successfully.", "success")

    except Exception as error:
        db.rollback()
        print("Order status update error:", error)
        flash("Unable to update order status.", "error")

    finally:
        cursor.close()
        db.close()

    return redirect(url_for(
        "main.admin_order_details",
        order_id=order_id
    ))


# =========================================================
# ADMIN PRODUCTS MANAGEMENT
# =========================================================

@main.route("/admin/products")
@admin_required
def admin_products():

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return redirect(url_for("main.admin_dashboard"))

    cursor = db.cursor(dictionary=True)

    try:
        search = request.args.get("search", "").strip()
        category_id = request.args.get("category_id", "").strip()
        status = request.args.get("status", "").strip()

        query = """
            SELECT
                p.*,
                c.category_name,
                COALESCE((
                    SELECT SUM(bi.stock_quantity)
                    FROM branch_inventory bi
                    WHERE bi.product_id = p.product_id
                ), 0) AS total_branch_stock
            FROM products p
            LEFT JOIN categories c ON p.category_id = c.category_id
            WHERE 1=1
        """

        params = []

        if search:
            query += " AND p.product_name LIKE %s"
            params.append(f"%{search}%")

        if category_id.isdigit():
            query += " AND p.category_id = %s"
            params.append(int(category_id))

        if status in ("Active", "Inactive"):
            query += " AND p.status = %s"
            params.append(status)

        query += " ORDER BY p.created_at DESC"

        cursor.execute(query, tuple(params))
        products = cursor.fetchall()

        cursor.execute("""
            SELECT category_id, category_name
            FROM categories
            WHERE status = 'Active'
            ORDER BY category_name
        """)
        categories = cursor.fetchall()

        cursor.execute("""
            SELECT
                COUNT(*) AS total_products,
                SUM(status = 'Active') AS active_products,
                SUM(status = 'Inactive') AS inactive_products
            FROM products
        """)
        product_stats = cursor.fetchone() or {}

        return render_template(
            "admin/products.html",
            products=products,
            categories=categories,
            product_stats=product_stats,
            search=search,
            selected_category=category_id,
            selected_status=status
        )

    except Exception as error:
        print("Products page error:", error)
        flash("Unable to load products.", "error")
        return redirect(url_for("main.admin_dashboard"))

    finally:
        cursor.close()
        db.close()


@main.route("/admin/products/new", methods=["GET", "POST"])
@admin_required
def admin_add_product():

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return redirect(url_for("main.admin_products"))

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT category_id, category_name
            FROM categories
            WHERE status = 'Active'
            ORDER BY category_name
        """)
        categories = cursor.fetchall()

        cursor.execute("""
            SELECT branch_id, branch_name
            FROM branches
            WHERE status = 'Active'
            ORDER BY branch_name
        """)
        branches = cursor.fetchall()

        if request.method == "GET":
            return render_template(
                "admin/product_form.html",
                product=None,
                categories=categories,
                branches=branches,
                form_title="Add New Product"
            )

        name = request.form.get("product_name", "").strip()
        description = request.form.get("product_description", "").strip()
        category_id = request.form.get("category_id", "").strip()
        price = request.form.get("price", "").strip()
        unit = request.form.get("unit", "Kg").strip()
        stock = request.form.get("stock_quantity", "0").strip()
        branch_id = request.form.get("branch_id", "").strip()
        status = request.form.get("status", "Active")
        featured = 1 if request.form.get("featured") else 0

        if not name or not price or not stock or not branch_id:
            flash("Complete all required product fields.", "error")
            return redirect(url_for("main.admin_add_product"))

        try:
            price = float(price)
            stock = float(stock)
            branch_id = int(branch_id)
            category_id = int(category_id) if category_id else None
        except (ValueError, TypeError):
            flash("Enter valid product values.", "error")
            return redirect(url_for("main.admin_add_product"))

        if price < 0 or stock < 0:
            flash("Price and stock cannot be negative.", "error")
            return redirect(url_for("main.admin_add_product"))

        if status not in ("Active", "Inactive"):
            status = "Active"

        cursor.execute("""
            SELECT branch_id
            FROM branches
            WHERE branch_id = %s AND status = 'Active'
        """, (branch_id,))

        if not cursor.fetchone():
            flash("Select a valid active branch.", "error")
            return redirect(url_for("main.admin_add_product"))

        if category_id:
            cursor.execute("""
                SELECT category_id
                FROM categories
                WHERE category_id = %s
            """, (category_id,))

            if not cursor.fetchone():
                flash("Selected category does not exist.", "error")
                return redirect(url_for("main.admin_add_product"))

        cursor.execute("""
            INSERT INTO products
                (category_id, product_name, product_description,
                 price, unit, stock_quantity, status, featured)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            category_id, name, description or None,
            price, unit, stock, status, featured
        ))

        product_id = cursor.lastrowid

        cursor.execute("""
            INSERT INTO branch_inventory
                (branch_id, product_id, stock_quantity)
            VALUES (%s, %s, %s)
        """, (branch_id, product_id, stock))

        db.commit()

        flash("Product added successfully.", "success")
        return redirect(url_for("main.admin_products"))

    except Exception as error:
        db.rollback()
        print("Add product error:", error)
        flash("Unable to add product. Check the entered information.", "error")
        return redirect(url_for("main.admin_products"))

    finally:
        cursor.close()
        db.close()


@main.route(
    "/admin/products/<int:product_id>/edit",
    methods=["GET", "POST"]
)
@admin_required
def admin_edit_product(product_id):

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return redirect(url_for("main.admin_products"))

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT *
            FROM products
            WHERE product_id = %s
        """, (product_id,))

        product = cursor.fetchone()

        if not product:
            flash("Product not found.", "error")
            return redirect(url_for("main.admin_products"))

        cursor.execute("""
            SELECT category_id, category_name
            FROM categories
            WHERE status = 'Active'
            ORDER BY category_name
        """)
        categories = cursor.fetchall()

        cursor.execute("""
            SELECT
                b.branch_id,
                b.branch_name,
                COALESCE(bi.stock_quantity, 0) AS stock_quantity
            FROM branches b
            LEFT JOIN branch_inventory bi
                ON b.branch_id = bi.branch_id
                AND bi.product_id = %s
            WHERE b.status = 'Active'
            ORDER BY b.branch_name
        """, (product_id,))
        branches = cursor.fetchall()

        if request.method == "GET":
            return render_template(
                "admin/product_form.html",
                product=product,
                categories=categories,
                branches=branches,
                form_title="Edit Product"
            )

        name = request.form.get("product_name", "").strip()
        description = request.form.get("product_description", "").strip()
        category_id = request.form.get("category_id", "").strip()
        price = request.form.get("price", "").strip()
        unit = request.form.get("unit", "Kg").strip()
        status = request.form.get("status", "Active")
        featured = 1 if request.form.get("featured") else 0

        if not name or not price:
            flash("Product name and price are required.", "error")
            return redirect(url_for(
                "main.admin_edit_product",
                product_id=product_id
            ))

        try:
            price = float(price)
            category_id = int(category_id) if category_id else None
        except (ValueError, TypeError):
            flash("Enter valid product values.", "error")
            return redirect(url_for(
                "main.admin_edit_product",
                product_id=product_id
            ))

        if price < 0:
            flash("Price cannot be negative.", "error")
            return redirect(url_for(
                "main.admin_edit_product",
                product_id=product_id
            ))

        if status not in ("Active", "Inactive"):
            status = "Active"

        if category_id:
            cursor.execute("""
                SELECT category_id
                FROM categories
                WHERE category_id = %s
            """, (category_id,))

            if not cursor.fetchone():
                flash("Selected category does not exist.", "error")
                return redirect(url_for(
                    "main.admin_edit_product",
                    product_id=product_id
                ))

        cursor.execute("""
            UPDATE products
            SET category_id = %s,
                product_name = %s,
                product_description = %s,
                price = %s,
                unit = %s,
                status = %s,
                featured = %s
            WHERE product_id = %s
        """, (
            category_id, name, description or None,
            price, unit, status, featured, product_id
        ))

        db.commit()

        flash("Product updated successfully.", "success")
        return redirect(url_for("main.admin_products"))

    except Exception as error:
        db.rollback()
        print("Edit product error:", error)
        flash("Unable to update product.", "error")
        return redirect(url_for("main.admin_products"))

    finally:
        cursor.close()
        db.close()


@main.route(
    "/admin/products/<int:product_id>/delete",
    methods=["POST"]
)
@admin_required
def admin_delete_product(product_id):

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return redirect(url_for("main.admin_products"))

    cursor = db.cursor()

    try:
        # Products are archived instead of physically deleted.
        # This preserves historical order records.
        cursor.execute("""
            UPDATE products
            SET status = 'Inactive'
            WHERE product_id = %s
        """, (product_id,))

        if cursor.rowcount:
            db.commit()
            flash("Product deactivated successfully.", "success")
        else:
            flash("Product not found.", "error")

    except Exception as error:
        db.rollback()
        print("Delete product error:", error)
        flash("Unable to deactivate product.", "error")

    finally:
        cursor.close()
        db.close()

    return redirect(url_for("main.admin_products"))


# =========================================================
# ADMIN CATEGORIES MANAGEMENT
# =========================================================

@main.route("/admin/categories")
@admin_required
def admin_categories():

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return redirect(url_for("main.admin_dashboard"))

    cursor = db.cursor(dictionary=True)

    try:
        search = request.args.get("search", "").strip()
        status = request.args.get("status", "").strip()

        query = """
            SELECT
                c.*,
                (
                    SELECT COUNT(*)
                    FROM products p
                    WHERE p.category_id = c.category_id
                ) AS product_count
            FROM categories c
            WHERE 1=1
        """

        params = []

        if search:
            query += " AND c.category_name LIKE %s"
            params.append(f"%{search}%")

        if status in ("Active", "Inactive"):
            query += " AND c.status = %s"
            params.append(status)

        query += " ORDER BY c.category_name"

        cursor.execute(query, tuple(params))
        categories = cursor.fetchall()

        cursor.execute("""
            SELECT
                COUNT(*) AS total_categories,
                SUM(status = 'Active') AS active_categories,
                SUM(status = 'Inactive') AS inactive_categories
            FROM categories
        """)
        category_stats = cursor.fetchone() or {}

        return render_template(
            "admin/categories.html",
            categories=categories,
            category_stats=category_stats,
            search=search,
            selected_status=status
        )

    except Exception as error:
        print("Categories page error:", error)
        flash("Unable to load categories.", "error")
        return redirect(url_for("main.admin_dashboard"))

    finally:
        cursor.close()
        db.close()


@main.route("/admin/categories/new", methods=["GET", "POST"])
@admin_required
def admin_add_category():

    if request.method == "GET":
        return render_template(
            "admin/category_form.html",
            category=None,
            form_title="Add New Category"
        )

    name = request.form.get("category_name", "").strip()
    description = request.form.get("description", "").strip()
    status = request.form.get("status", "Active")

    if not name:
        flash("Category name is required.", "error")
        return redirect(url_for("main.admin_add_category"))

    if status not in ("Active", "Inactive"):
        status = "Active"

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return redirect(url_for("main.admin_categories"))

    cursor = db.cursor()

    try:
        cursor.execute("""
            INSERT INTO categories
                (category_name, description, status)
            VALUES (%s, %s, %s)
        """, (name, description or None, status))

        db.commit()

        flash("Category created successfully.", "success")
        return redirect(url_for("main.admin_categories"))

    except Exception as error:
        db.rollback()
        print("Add category error:", error)
        flash(
            "Unable to create category. The category name may already exist.",
            "error"
        )
        return redirect(url_for("main.admin_add_category"))

    finally:
        cursor.close()
        db.close()


@main.route(
    "/admin/categories/<int:category_id>/edit",
    methods=["GET", "POST"]
)
@admin_required
def admin_edit_category(category_id):

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return redirect(url_for("main.admin_categories"))

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT *
            FROM categories
            WHERE category_id = %s
        """, (category_id,))

        category = cursor.fetchone()

        if not category:
            flash("Category not found.", "error")
            return redirect(url_for("main.admin_categories"))

        if request.method == "GET":
            return render_template(
                "admin/category_form.html",
                category=category,
                form_title="Edit Category"
            )

        name = request.form.get("category_name", "").strip()
        description = request.form.get("description", "").strip()
        status = request.form.get("status", "Active")

        if not name:
            flash("Category name is required.", "error")
            return redirect(url_for(
                "main.admin_edit_category",
                category_id=category_id
            ))

        if status not in ("Active", "Inactive"):
            status = "Active"

        cursor.execute("""
            UPDATE categories
            SET category_name = %s,
                description = %s,
                status = %s
            WHERE category_id = %s
        """, (
            name, description or None, status, category_id
        ))

        db.commit()

        flash("Category updated successfully.", "success")
        return redirect(url_for("main.admin_categories"))

    except Exception as error:
        db.rollback()
        print("Edit category error:", error)
        flash(
            "Unable to update category. Check whether its name is already used.",
            "error"
        )
        return redirect(url_for("main.admin_categories"))

    finally:
        cursor.close()
        db.close()


@main.route(
    "/admin/categories/<int:category_id>/delete",
    methods=["POST"]
)
@admin_required
def admin_delete_category(category_id):

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return redirect(url_for("main.admin_categories"))

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM products
            WHERE category_id = %s
        """, (category_id,))

        product_count = cursor.fetchone()["total"]

        if product_count > 0:
            flash(
                "This category contains products. "
                "Reassign those products before deleting it.",
                "error"
            )
            return redirect(url_for("main.admin_categories"))

        cursor.execute("""
            DELETE FROM categories
            WHERE category_id = %s
        """, (category_id,))

        db.commit()

        flash("Category deleted successfully.", "success")

    except Exception as error:
        db.rollback()
        print("Delete category error:", error)
        flash("Unable to delete category.", "error")

    finally:
        cursor.close()
        db.close()

    return redirect(url_for("main.admin_categories"))


# =========================================================
# ADMIN BRANCH MANAGEMENT
# =========================================================

@main.route("/admin/branches")
@admin_required
def admin_branches():

    db = get_db_connection()

    if not db:
        flash("Database connection failed.", "error")
        return redirect(url_for("main.admin_dashboard"))

    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                b.branch_id,
                b.branch_name,
                b.location,
                b.status,

                COALESCE(o.total_orders, 0) AS total_orders,
                COALESCE(o.total_sales, 0) AS total_sales,

                COALESCE(i.stocked_products, 0) AS stocked_products,
                COALESCE(i.total_stock_units, 0) AS total_stock_units,
                COALESCE(i.low_stock_products, 0) AS low_stock_products

            FROM branches b

            LEFT JOIN (
                SELECT
                    branch_id,
                    COUNT(*) AS total_orders,
                    SUM(
                        CASE
                            WHEN order_status != 'Cancelled'
                            THEN total_amount
                            ELSE 0
                        END
                    ) AS total_sales
                FROM orders
                GROUP BY branch_id
            ) o ON b.branch_id = o.branch_id

            LEFT JOIN (
                SELECT
                    branch_id,
                    COUNT(*) AS stocked_products,
                    SUM(stock_quantity) AS total_stock_units,
                    SUM(
                        CASE
                            WHEN stock_quantity <= 10 THEN 1
                            ELSE 0
                        END
                    ) AS low_stock_products
                FROM branch_inventory
                GROUP BY branch_id
            ) i ON b.branch_id = i.branch_id

            ORDER BY b.branch_name
        """)

        branches = cursor.fetchall()

        total_branches = len(branches)
        active_branches = sum(
            1 for branch in branches
            if branch["status"] == "Active"
        )

        total_orders = sum(
            int(branch["total_orders"] or 0)
            for branch in branches
        )

        total_sales = sum(
            float(branch["total_sales"] or 0)
            for branch in branches
        )

        total_stock_units = sum(
            float(branch["total_stock_units"] or 0)
            for branch in branches
        )

        return render_template(
            "admin/branches.html",
            branches=branches,
            total_branches=total_branches,
            active_branches=active_branches,
            total_orders=total_orders,
            total_sales=total_sales,
            total_stock_units=total_stock_units
        )

    except Exception as error:
        print("Branch management error:", error)
        flash("Unable to load branch information.", "error")
        return redirect(url_for("main.admin_dashboard"))

    finally:
        cursor.close()
        db.close()


# =========================================================
# ADMIN LOGOUT
# =========================================================

@main.route("/admin/logout")
@admin_required
def admin_logout():

    session.clear()

    flash("You have been logged out successfully.", "success")

    return redirect(url_for("main.admin_login"))
# =========================================================
# GOOGLE SEARCH CONSOLE - XML SITEMAP
# =========================================================

@main.route("/sitemap.xml")
def sitemap():

    from flask import make_response
    from datetime import datetime, timezone

    pages = [
        {
           "loc": url_for("main.index", _external=True, _scheme="https"),
            "changefreq": "daily",
            "priority": "1.0"
        }
    ]

    xml = render_template(
        "sitemap.xml",
        pages=pages,
        lastmod=datetime.now(timezone.utc).strftime("%Y-%m-%d")
    )

    response = make_response(xml)
    response.headers["Content-Type"] = "application/xml; charset=utf-8"

    return response
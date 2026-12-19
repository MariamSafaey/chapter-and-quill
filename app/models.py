from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from app import db

# An order only counts as a completed purchase once it has been delivered.
COMPLETED_ORDER_STATUSES = ("Delivered",)

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    orders = db.relationship("Order", back_populates="user", lazy="dynamic")
    wishlist_items = db.relationship("WishlistItem", back_populates="user", cascade="all, delete-orphan")
    cart_items = db.relationship("CartItem", back_populates="user", cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    slug = db.Column(db.String(120), unique=True, nullable=False)

class Book(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(220), nullable=False, index=True)
    author = db.Column(db.String(180), nullable=False)
    isbn = db.Column(db.String(30), index=True)
    publisher = db.Column(db.String(180))
    edition = db.Column(db.String(80))
    publication_year = db.Column(db.Integer)
    language = db.Column(db.String(40), default="English")
    pages = db.Column(db.Integer)
    description = db.Column(db.Text)
    cover_url = db.Column(db.String(500))
    price = db.Column(db.Numeric(10, 2), nullable=False)
    stock = db.Column(db.Integer, default=0, nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"))
    category = db.relationship("Category")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviews = db.relationship("Review", back_populates="book", cascade="all, delete-orphan")

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(24), unique=True, nullable=False, index=True)
    customer_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    governorate = db.Column(db.String(100), nullable=True)
    city = db.Column(db.String(100), nullable=True)
    address = db.Column(db.Text, nullable=False)
    notes = db.Column(db.Text)
    subtotal = db.Column(db.Numeric(10, 2), nullable=False)
    delivery_fee = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    total = db.Column(db.Numeric(10, 2), nullable=False)
    payment_method = db.Column(db.String(30), default="Cash on Delivery", nullable=False)
    status = db.Column(db.String(30), default="Pending", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True, index=True)
    receipts = db.relationship("PaymentReceipt", back_populates="order",
                               cascade="all, delete-orphan", order_by="PaymentReceipt.id")
    # Optional address for guests, so an order confirmation can be delivered.
    email = db.Column(db.String(180), nullable=True)
    # Language the customer was shopping in; their emails follow it.
    lang = db.Column(db.String(8), nullable=True)
    user = db.relationship("User", back_populates="orders")
    items = db.relationship("OrderItem", backref="order", cascade="all, delete-orphan")

    @property
    def latest_receipt(self):
        return self.receipts[-1] if self.receipts else None


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey("book.id"), nullable=True)
    title_snapshot = db.Column(db.String(220), nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)


class WishlistItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    book_id = db.Column(db.Integer, db.ForeignKey("book.id"), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship("User", back_populates="wishlist_items")
    book = db.relationship("Book")
    __table_args__ = (db.UniqueConstraint("user_id", "book_id", name="uq_wishlist_user_book"),)


class CartItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    book_id = db.Column(db.Integer, db.ForeignKey("book.id"), nullable=False, index=True)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    user = db.relationship("User", back_populates="cart_items")
    book = db.relationship("Book")
    __table_args__ = (db.UniqueConstraint("user_id", "book_id", name="uq_cart_user_book"),)


class Review(db.Model):
    """A customer review for one book. Guests may review (user_id stays NULL);
    a signed-in customer may leave one review per book."""
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey("book.id"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True, index=True)
    reviewer_name = db.Column(db.String(120), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    title = db.Column(db.String(160))
    body = db.Column(db.Text, nullable=False)
    is_approved = db.Column(db.Boolean, default=True, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    book = db.relationship("Book", back_populates="reviews")
    user = db.relationship("User")
    votes = db.relationship("ReviewVote", back_populates="review", cascade="all, delete-orphan")
    __table_args__ = (db.UniqueConstraint("book_id", "user_id", name="uq_review_book_user"),)

    @property
    def helpful_count(self):
        return len(self.votes)


class ReviewVote(db.Model):
    """One 'helpful' vote per review per visitor. Signed-in customers are keyed by
    their account; guests by a random key kept in their session."""
    id = db.Column(db.Integer, primary_key=True)
    review_id = db.Column(db.Integer, db.ForeignKey("review.id"), nullable=False, index=True)
    voter_key = db.Column(db.String(80), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    review = db.relationship("Review", back_populates="votes")
    __table_args__ = (db.UniqueConstraint("review_id", "voter_key", name="uq_review_vote"),)



class PaymentReceipt(db.Model):
    """A transfer receipt a customer uploaded, kept with the order it proves.

    The bytes live in this row (bytea on Postgres, BLOB on SQLite) so the proof
    of payment survives a deploy or a restart on a host with no disk. The
    metadata is here for the admin to review and audit.
    """
    __tablename__ = "payment_receipt"

    id = db.Column(db.Integer, primary_key=True)
    public_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False, index=True)
    stored_name = db.Column(db.String(80), nullable=False)
    original_name = db.Column(db.String(200), nullable=False)
    mime = db.Column(db.String(40), nullable=False)
    byte_size = db.Column(db.Integer, nullable=False)
    sha256 = db.Column(db.String(64), nullable=False)
    status = db.Column(db.String(20), default="pending", nullable=False, index=True)
    rejection_reason = db.Column(db.String(500))
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    reviewed_at = db.Column(db.DateTime)
    reviewed_by = db.Column(db.String(180))
    # The file itself. NULL only on receipts uploaded before this column
    # existed, which are still read from disk.
    data = db.Column(db.LargeBinary, nullable=True)
    order = db.relationship("Order", back_populates="receipts")


class Setting(db.Model):
    """One editable store setting, so the owner can change it from the admin
    without a deploy. Environment variables are only the fallback."""
    __tablename__ = "app_setting"

    key = db.Column(db.String(60), primary_key=True)
    value = db.Column(db.Text, nullable=False, default="")
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ReadingList(db.Model):
    """A curated set of books, usually one course's syllabus, that can be bought in one tap."""
    __tablename__ = "reading_list"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    slug = db.Column(db.String(180), unique=True, nullable=False, index=True)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    entries = db.relationship("ReadingListEntry", back_populates="reading_list",
                              cascade="all, delete-orphan", order_by="ReadingListEntry.position")

    @property
    def books(self):
        return [e.book for e in self.entries if e.book]


class ReadingListEntry(db.Model):
    __tablename__ = "reading_list_entry"
    id = db.Column(db.Integer, primary_key=True)
    list_id = db.Column(db.Integer, db.ForeignKey("reading_list.id"), nullable=False, index=True)
    book_id = db.Column(db.Integer, db.ForeignKey("book.id"), nullable=False)
    position = db.Column(db.Integer, default=0, nullable=False)
    reading_list = db.relationship("ReadingList", back_populates="entries")
    book = db.relationship("Book")
    __table_args__ = (db.UniqueConstraint("list_id", "book_id", name="uq_list_book"),)

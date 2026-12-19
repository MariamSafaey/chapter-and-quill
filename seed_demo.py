"""Demo data for Chapter & Quill.

Run once from the project root:  python seed_demo.py
Idempotent: existing categories/books/orders are left alone.
"""
from decimal import Decimal

from app import create_app, db
from app.models import Book, Category, Order, OrderItem

CATEGORIES = [
    ("Computer Science", "computer-science"),
    ("Mathematics", "mathematics"),
    ("Engineering", "engineering"),
    ("Business & Economics", "business-economics"),
    ("Life Sciences", "life-sciences"),
    ("Literature & Writing", "literature-writing"),
    ("Psychology", "psychology"),
]

# (title, author, isbn, publisher, edition, year, pages, category, price, stock, description)
BOOKS = [
    ("Introduction to Algorithms", "Thomas H. Cormen, Charles E. Leiserson, Ronald L. Rivest, Clifford Stein",
     "9780262033848", "MIT Press", "3rd edition", 2009, 1312, "Computer Science", "1450.00", 12,
     "The standard reference on algorithms, covering sorting, data structures, graph algorithms, dynamic programming and NP-completeness with rigorous analysis throughout."),
    ("Artificial Intelligence: A Modern Approach", "Stuart Russell, Peter Norvig",
     "9780134610993", "Pearson", "4th edition", 2020, 1136, "Computer Science", "1980.00", 7,
     "A broad survey of intelligent agents, search, probabilistic reasoning, machine learning and robotics, used as the core text in AI courses worldwide."),
    ("Effective Java", "Joshua Bloch",
     "9780134685991", "Addison-Wesley", "3rd edition", 2017, 416, "Computer Science", "890.00", 9,
     "Ninety practical rules for writing clear, correct and maintainable Java, from object creation and generics to concurrency."),
    ("Design Patterns: Elements of Reusable Object-Oriented Software", "Erich Gamma, Richard Helm, Ralph Johnson, John Vlissides",
     "9780201633610", "Addison-Wesley", "1st edition", 1994, 395, "Computer Science", "760.00", 4,
     "The original catalogue of twenty-three design patterns that shaped how object-oriented software is structured and discussed."),
    ("Structure and Interpretation of Computer Programs", "Harold Abelson, Gerald Jay Sussman",
     "9780262510875", "MIT Press", "2nd edition", 1996, 657, "Computer Science", "720.00", 6,
     "A foundational text on abstraction, recursion and the design of programs, still used to teach the principles behind computation."),
    ("Code Complete", "Steve McConnell",
     "9780735619678", "Microsoft Press", "2nd edition", 2004, 960, "Computer Science", "680.00", 3,
     "A practical handbook on software construction: naming, routines, defensive programming, testing and code quality."),
    ("Linear Algebra Done Right", "Sheldon Axler",
     "9783319110790", "Springer", "3rd edition", 2015, 340, "Mathematics", "640.00", 10,
     "A proof-first treatment of vector spaces and linear maps that develops determinants last, favoured in honours courses."),
    ("Linear Algebra and Its Applications", "David C. Lay, Steven R. Lay, Judi J. McDonald",
     "9780321982384", "Pearson", "5th edition", 2016, 576, "Mathematics", "830.00", 8,
     "An applied introduction to linear systems, matrices, eigenvalues and orthogonality, with a strong emphasis on geometric intuition."),
    ("Engineering Mechanics: Dynamics", "R. C. Hibbeler",
     "9780133915389", "Pearson", "14th edition", 2015, 768, "Engineering", "1120.00", 5,
     "Kinematics and kinetics of particles and rigid bodies, with worked examples and problems drawn from real engineering systems."),
    ("Principles of Economics", "N. Gregory Mankiw",
     "9781305585126", "Cengage Learning", "8th edition", 2017, 888, "Business & Economics", "1240.00", 11,
     "An accessible introduction to micro and macroeconomics: markets, elasticity, competition, inflation and growth."),
    ("Marketing Management", "Philip Kotler, Kevin Lane Keller",
     "9780133856460", "Pearson", "15th edition", 2015, 816, "Business & Economics", "1050.00", 2,
     "The classic graduate text on brand strategy, segmentation, pricing and channel management, built around real case work."),
    ("Campbell Biology", "Lisa A. Urry, Michael L. Cain, Steven A. Wasserman, Peter V. Minorsky, Jane B. Reece",
     "9780134093413", "Pearson", "11th edition", 2017, 1488, "Life Sciences", "1690.00", 6,
     "The standard first-year biology text: cell biology, genetics, evolution, plant and animal physiology, and ecology."),
    ("Organic Chemistry", "Jonathan Clayden, Nick Greeves, Stuart Warren",
     "9780199270293", "Oxford University Press", "2nd edition", 2012, 1234, "Life Sciences", "1380.00", 0,
     "A mechanistic approach to organic chemistry that explains reactions through structure and electron flow rather than memorisation."),
    ("The Elements of Style", "William Strunk Jr., E. B. White",
     "9780205309023", "Longman", "4th edition", 2001, 105, "Literature & Writing", "320.00", 14,
     "The short, opinionated guide to English usage, punctuation and clear prose that generations of writers keep within reach."),
    ("Thinking, Fast and Slow", "Daniel Kahneman",
     "9780374533557", "Farrar, Straus and Giroux", "1st edition", 2011, 499, "Psychology", "480.00", 7,
     "An account of the two systems that drive judgement and choice, and of the biases that follow from them."),
]

ORDERS = [
    ("CQ-7B4C21A9E0", "Nour Hassan", "01001234567", "Cairo", "Nasr City",
     "12 Mostafa El-Nahhas St., Apt 4, Nasr City, Cairo", "Please call before delivery.",
     "Confirmed", [("Linear Algebra Done Right", "640.00", 1), ("The Elements of Style", "320.00", 1)]),
    ("CQ-2F8D93C154", "Youssef Adel", "01122334455", "Giza", "Dokki",
     "8 El-Tahrir St., Dokki, Giza", "",
     "Shipped", [("Campbell Biology", "1690.00", 1), ("Effective Java", "890.00", 1)]),
]


def seed():
    """Add the catalogue to a database that does not have it yet.

    Runs inside an application context (bootstrap.py and run() both open one),
    and is idempotent: books are matched by ISBN, categories by slug.
    """
    for name, slug in CATEGORIES:
        if not Category.query.filter_by(slug=slug).first():
            db.session.add(Category(name=name, slug=slug))
    db.session.commit()

    by_name = {c.name: c for c in Category.query.all()}
    for (title, author, isbn, publisher, edition, year, pages, cat, price, stock, desc) in BOOKS:
        if Book.query.filter_by(isbn=isbn).first():
            continue
        db.session.add(Book(
            title=title, author=author, isbn=isbn, publisher=publisher, edition=edition,
            publication_year=year, language="English", pages=pages,
            description=desc, cover_url=f"/static/covers/{isbn}.jpg",
            price=Decimal(price), stock=stock, category_id=by_name[cat].id,
        ))
    db.session.commit()

    for (number, name, phone, gov, city, address, notes, status, items) in ORDERS:
        if Order.query.filter_by(order_number=number).first():
            continue
        subtotal = sum(Decimal(price) * qty for _, price, qty in items)
        order = Order(order_number=number, customer_name=name, phone=phone, governorate=gov,
                      city=city, address=address, notes=notes, subtotal=subtotal,
                      delivery_fee=Decimal("50.00"), total=subtotal + Decimal("50.00"),
                      payment_method="Cash on Delivery", status=status)
        db.session.add(order)
        for title, price, qty in items:
            book = Book.query.filter_by(title=title).first()
            db.session.add(OrderItem(order=order, book_id=book.id if book else None,
                                     title_snapshot=title, unit_price=Decimal(price), quantity=qty))
    db.session.commit()

    print(f"categories: {Category.query.count()}")
    print(f"books: {Book.query.count()}")
    print(f"orders: {Order.query.count()}")


def run():
    app = create_app()
    with app.app_context():
        seed()


if __name__ == "__main__":
    run()

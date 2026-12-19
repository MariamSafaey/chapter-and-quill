"""Demo reviews for Chapter & Quill.

Run once from the project root:  python seed_reviews.py
Idempotent: reviews whose (book, reviewer) pair already exists are left alone.
"""
from datetime import datetime, timedelta

from app import create_app, db
from app.models import Book, Review

# (ISBN, reviewer name, rating, title, body)
REVIEWS = [
    ("9780262033848", "Yasmine Adel", 5, "Still the definitive reference",
     "I bought this for a algorithms course and ended up reading chapters that were not on the syllabus. The proofs are dense but the intuition sections earn their place. Worth the price for a whole degree."),
    ("9780262033848", "Omar Khalil", 4, "Heavy, but it teaches you to think",
     "Excellent coverage of dynamic programming and graph algorithms. The exercises are hard in the best way. Only complaint: the paper is thin for a book this size."),
    ("9780134610993", "Nourhan Sabry", 5, "The map of the whole field",
     "I use it as a reference almost weekly. Every chapter ends with enough direction to keep reading on your own, and the probabilistic reasoning part is unusually clear."),
    ("9780134610993", "Karim Mostafa", 4, "Comprehensive and readable",
     "Arrived in two days, well packed. The 4th edition's new material on deep learning is a welcome addition, though it still reads like a survey rather than a tutorial."),
    ("9780134685991", "Ahmed Gamal", 5, "Changed how I write Java",
     "I read a rule a day on my commute. Six months later my code reviews are shorter and my colleagues stopped arguing about the same things."),
    ("9780201633610", "Salma Fouad", 4, "Dated examples, timeless ideas",
     "The C++ examples show their age, but the patterns themselves still describe how good object-oriented systems are shaped. A book to own, not to borrow."),
    ("9780262510875", "Mariam Habib", 5, "Beautiful and brutal",
     "The first chapter rearranged my brain. Not a gentle introduction, but nothing else teaches abstraction this well."),
    ("9780735619678", "Hoda Rashad", 4, "The book I wish I had in year one",
     "Practical advice on naming, routines and defensive code. Some of it is common sense written down carefully, which is exactly why it is useful."),
    ("9783319110790", "Tarek Sami", 5, "Proofs that feel inevitable",
     "Axler builds everything from linear maps and it clicks. The determinant chapter at the end is worth the wait."),
    ("9780321982384", "Farida El-Sayed", 4, "Good balance of theory and practice",
     "The geometric intuition sections are the reason I passed. The online supplements referenced in the book are not included, which is my only gripe."),
    ("9780133915389", "Youssef Adel", 5, "Worked examples that actually help",
     "Every problem I struggled with in class had a worked twin in this book. Heavy to carry, easy to learn from."),
    ("9781305585126", "Menna Sherif", 4, "Clear, if a little traditional",
     "Mankiw explains markets better than any lecturer I have had. It leans on classical framing, so pair it with something more critical."),
    ("9780133856460", "Khaled Nabil", 4, "Dense but organised",
     "The case studies carry the book. It is a lot to read in one semester, so plan around the frameworks you actually need."),
    ("9780134093413", "Dina Fathy", 5, "The one biology book you keep",
     "Diagrams are outstanding and the end-of-chapter summaries saved me before every exam. Expensive, and worth it."),
    ("9780199270293", "Amr Hassan", 5, "Mechanisms, not memorisation",
     "Clayden teaches you to reason about reactions. I stopped memorising and started predicting, which is the whole point."),
    ("9780205309023", "Rania Fouad", 4, "Short, sharp, still relevant",
     "The essay format makes it easy to dip into. Some advice is dated for modern documentation, but the thinking behind it is not."),
    ("9780374533557", "Nour Zaki", 5, "A book that stays with you",
     "I read it twice. The second time I understood how carefully the argument is built. One of the few academic books I have recommended to friends outside the field."),
    ("9780134093413", "Hassan Ali", 3, "Great content, awkward binding",
     "No complaints about the text, but the binding on my copy started separating after a month of daily use in a backpack."),
]


def seed():
    """Add the demo reviews. Runs inside an application context, idempotently."""
    created = 0
    now = datetime.utcnow()
    for index, (isbn, name, rating, title, body) in enumerate(REVIEWS):
        book = Book.query.filter_by(isbn=isbn).first()
        if not book:
            continue
        if Review.query.filter_by(book_id=book.id, reviewer_name=name).first():
            continue
        db.session.add(Review(book_id=book.id, reviewer_name=name, rating=rating,
                              title=title, body=body,
                              created_at=now - timedelta(days=index * 3 + 1)))
        created += 1
    db.session.commit()
    print(f"Reviews added: {created} · total in database: {Review.query.count()}")


def main():
    app = create_app()
    with app.app_context():
        seed()


if __name__ == "__main__":
    main()

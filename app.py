import os
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, date

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///mealprep.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# Models
class Recipe(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    ingredients = db.Column(db.Text, nullable=False)  # comma-separated
    cook = db.Column(db.String(100), nullable=True)  # assigned person
    day = db.Column(db.String(20), nullable=True)  # day of week
    dietary_tags = db.Column(db.String(200), nullable=True)  # comma-separated
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class PantryItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False, unique=True)
    quantity = db.Column(db.String(100), nullable=True)

class GroceryItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(100), nullable=True)
    price_estimate = db.Column(db.Float, nullable=True, default=0.0)
    store = db.Column(db.String(100), nullable=True)
    purchased = db.Column(db.Boolean, default=False)
    recipe_id = db.Column(db.Integer, db.ForeignKey('recipe.id'), nullable=True)
    recipe = db.relationship('Recipe', backref=db.backref('grocery_items', lazy=True))

# Price comparison data (simulated)
STORE_PRICES = {
    'Walmart': {'chicken breast': 3.99, 'rice': 1.99, 'broccoli': 1.49, 'olive oil': 5.49, 'garlic': 0.79, 'pasta': 1.29, 'tomato sauce': 2.49, 'bell pepper': 1.19, 'onion': 0.89, 'black beans': 0.99, 'corn': 1.09, 'tortilla': 2.99, 'cheese': 3.49, 'sour cream': 2.29},
    'Food Lion': {'chicken breast': 4.29, 'rice': 2.19, 'broccoli': 1.59, 'olive oil': 5.99, 'garlic': 0.89, 'pasta': 1.19, 'tomato sauce': 2.79, 'bell pepper': 1.29, 'onion': 0.99, 'black beans': 1.09, 'corn': 1.19, 'tortilla': 3.29, 'cheese': 3.79, 'sour cream': 2.49},
    'Aldi': {'chicken breast': 3.49, 'rice': 1.79, 'broccoli': 1.29, 'olive oil': 4.99, 'garlic': 0.69, 'pasta': 1.09, 'tomato sauce': 2.29, 'bell pepper': 1.09, 'onion': 0.79, 'black beans': 0.89, 'corn': 0.99, 'tortilla': 2.49, 'cheese': 2.99, 'sour cream': 1.99}
}

def get_best_price(ingredient_name):
    """Return (store, price) for the cheapest option."""
    best_store = None
    best_price = float('inf')
    for store, prices in STORE_PRICES.items():
        price = prices.get(ingredient_name.lower())
        if price and price < best_price:
            best_price = price
            best_store = store
    return best_store, best_price

def deduplicate_ingredients(recipes):
    """Aggregate all ingredients from a list of recipes, deduplicated and counted."""
    from collections import Counter
    all_ingredients = []
    for r in recipes:
        ings = [i.strip().lower() for i in r.ingredients.split(',') if i.strip()]
        all_ingredients.extend(ings)
    return dict(Counter(all_ingredients))

def subtract_pantry(ingredients_dict):
    """Remove pantry items from ingredient list (simple name match)."""
    pantry_names = set(item.name.lower() for item in PantryItem.query.all())
    result = {}
    for ing, count in ingredients_dict.items():
        if ing in pantry_names:
            result[ing] = max(0, count - 1)  # assume you have at least one unit
        else:
            result[ing] = count
    return {k: v for k, v in result.items() if v > 0}

# Create tables
with app.app_context():
    db.create_all()

@app.route('/')
def index():
    recipes = Recipe.query.order_by(Recipe.day, Recipe.name).all()
    pantry_items = PantryItem.query.all()
    grocery_items = GroceryItem.query.order_by(GroceryItem.store, GroceryItem.category).all()
    # Compute shopping list from recipes
    all_ingredients = deduplicate_ingredients(Recipe.query.all())
    needed_ingredients = subtract_pantry(all_ingredients)
    # Price comparison for needed items
    price_data = {}
    for ing in needed_ingredients:
        store, price = get_best_price(ing)
        price_data[ing] = {'store': store, 'price': price}
    return render_template('index.html', recipes=recipes, pantry_items=pantry_items,
                           grocery_items=grocery_items, needed_ingredients=needed_ingredients,
                           price_data=price_data, stores=STORE_PRICES)

@app.route('/recipe/add', methods=['POST'])
def add_recipe():
    name = request.form.get('name')
    ingredients = request.form.get('ingredients')
    cook = request.form.get('cook')
    day = request.form.get('day')
    dietary_tags = request.form.get('dietary_tags')
    if name and ingredients:
        recipe = Recipe(name=name, ingredients=ingredients, cook=cook, day=day, dietary_tags=dietary_tags)
        db.session.add(recipe)
        db.session.commit()
        flash('Recipe added!')
    return redirect(url_for('index'))

@app.route('/recipe/<int:id>/delete', methods=['POST'])
def delete_recipe(id):
    recipe = Recipe.query.get_or_404(id)
    db.session.delete(recipe)
    db.session.commit()
    flash('Recipe deleted.')
    return redirect(url_for('index'))

@app.route('/pantry/add', methods=['POST'])
def add_pantry():
    name = request.form.get('name')
    quantity = request.form.get('quantity')
    if name:
        existing = PantryItem.query.filter_by(name=name).first()
        if not existing:
            item = PantryItem(name=name, quantity=quantity)
            db.session.add(item)
            db.session.commit()
            flash('Pantry item added!')
        else:
            flash('Item already in pantry.')
    return redirect(url_for('index'))

@app.route('/pantry/<int:id>/delete', methods=['POST'])
def delete_pantry(id):
    item = PantryItem.query.get_or_404(id)
    db.session.delete(item)
    db.session.commit()
    flash('Pantry item removed.')
    return redirect(url_for('index'))

@app.route('/grocery/<int:id>/toggle', methods=['POST'])
def toggle_grocery(id):
    item = GroceryItem.query.get_or_404(id)
    item.purchased = not item.purchased
    db.session.commit()
    return redirect(url_for('index'))

@app.route('/grocery/add', methods=['POST'])
def add_grocery():
    name = request.form.get('name')
    category = request.form.get('category')
    store = request.form.get('store')
    if name:
        item = GroceryItem(name=name, category=category, store=store)
        db.session.add(item)
        db.session.commit()
        flash('Grocery item added!')
    return redirect(url_for('index'))

@app.route('/grocery/<int:id>/delete', methods=['POST'])
def delete_grocery(id):
    item = GroceryItem.query.get_or_404(id)
    db.session.delete(item)
    db.session.commit()
    flash('Grocery item removed.')
    return redirect(url_for('index'))

@app.route('/sync', methods=['POST'])
def sync_grocery_list():
    """Auto-generate grocery list from recipes minus pantry."""
    all_ingredients = deduplicate_ingredients(Recipe.query.all())
    needed = subtract_pantry(all_ingredients)
    for ing_name, count in needed.items():
        store, price = get_best_price(ing_name)
        # Check if already in grocery list
        existing = GroceryItem.query.filter_by(name=ing_name).first()
        if not existing:
            item = GroceryItem(name=ing_name, store=store, price_estimate=price, category='Auto')
            db.session.add(item)
        else:
            existing.store = store
            existing.price_estimate = price
    db.session.commit()
    flash('Grocery list synced from recipes and pantry!')
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)
# trying
# works
# good enough

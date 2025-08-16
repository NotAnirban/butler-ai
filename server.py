import os, json, requests, logging
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv
import base64, time
import re
from urllib.parse import urlparse

load_dotenv()

app = Flask(__name__, static_folder='.', static_url_path='')
CORS(app)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("cookmate")

OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '').strip()
OPENROUTER_API_KEY = os.getenv('OPENROUTER_API_KEY', '').strip()

CUISINES = ["All","American","Italian","Indian","Mediterranean","Mexican","Other"]

def _first(*args):
    for x in args:
        if x:
            return x
    return None

def choose_provider(client_keys: dict):
    if not isinstance(client_keys, dict):
        client_keys = {}
    ck_openai = client_keys.get('openai')
    ck_or = client_keys.get('openrouter')
    if ck_openai or OPENAI_API_KEY:
        return 'openai', _first(ck_openai, OPENAI_API_KEY)
    if ck_or or OPENROUTER_API_KEY:
        return 'openrouter', _first(ck_or, OPENROUTER_API_KEY)
    return None, None

def openai_chat(prompt: str, system: str, key: str, model: str):
    r = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [{"role":"system","content":system},{"role":"user","content":prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0.6
        },
        timeout=60
    )
    r.raise_for_status()
    return json.loads(r.json()["choices"][0]["message"]["content"])

def openrouter_chat(prompt: str, system: str, key: str, model: str):
    r = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {key}",
            "HTTP-Referer": "http://localhost",
            "X-Title": "CookMate",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": [{"role":"system","content":system},{"role":"user","content":prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0.6
        },
        timeout=60
    )
    r.raise_for_status()
    return json.loads(r.json()["choices"][0]["message"]["content"])

def call_ai_json(prompt: str, system: str, client_keys: dict):
    provider, key = choose_provider(client_keys)
    if not provider or not key:
        raise RuntimeError("No API key configured. Add a key in Settings or .env")
    if provider == 'openai':
        model = os.getenv('OPENAI_MODEL', 'gpt-4o-mini')
        return openai_chat(prompt, system, key, model)
    else:
        model = os.getenv('OPENROUTER_MODEL', 'openai/gpt-4o-mini')
        return openrouter_chat(prompt, system, key, model)

# --- Butler.AI home (new) ---
@app.route('/')
def buildr_home():
    # Serve the new Buildr landing page
    return send_from_directory('.', 'buildr.html')

# Serve local assets (images, etc.) from the project folder
@app.route('/assets/<path:filename>')
def serve_assets(filename):
    return send_from_directory('.', filename)


# --- CookMate UI (moved) ---
@app.route('/cookmate/')
def cookmate_ui():
    # Serve the existing CookMate front-end (your current index.html)
    return send_from_directory('.', 'index.html')

# --- FlexValet UI ---
@app.route('/workout/')
def workout_ui():
    return send_from_directory('.', 'workout.html')

# --- RoamCrafter UI ---
@app.route('/trip/')
def trip_ui():
    return send_from_directory('.', 'trip.html')

@app.route('/api/suggest', methods=['POST'])
def suggest():
    data = request.get_json(force=True)
    ingredients = [s.strip().lower() for s in data.get('ingredients', []) if isinstance(s, str) and s.strip()]
    cuisine = (data.get('cuisine') or 'All').strip().title()
    if cuisine not in CUISINES:
        cuisine = 'All'
    client_keys = data.get('client_keys', {})

    system = """You are an expert home chef.
Return ONLY valid JSON with this shape:
{"dishes":[{"name":str,"cuisine":str,"shortDescription":str,"requiredIngredients":[str,...]}]}.
Rules:
• EXACTLY 5 dishes.
• Every dish MUST use at least one of the user's ingredients.
• "cuisine" must be one of: American, Italian, Indian, Mediterranean, Mexican, Other.
• If cuisine_filter = 'All', provide a varied assortment spanning multiple cuisines.
• Otherwise, ALL dishes must be typical of that single cuisine.
• Keep requiredIngredients minimal and practical (3–8 items).
• shortDescription: one friendly sentence."""

    user = f"""User ingredients: {', '.join(ingredients) if ingredients else '(none given)'}.
Cuisine filter: {cuisine}.
Produce the dishes now."""

    try:
        result = call_ai_json(user, system, client_keys)
        result.setdefault('_meta', {})['fallbackUsed'] = False
        return jsonify(result)
    except Exception as e:
        # Fallback static suggestions by cuisine
        log.warning('Suggest error -> fallback: %s', e)
        fallback_map = {
            "American":[
                ("BBQ Chicken Quesadilla","American","Melty quesadilla with smoky chicken.",["chicken","cheese","tortilla","bbq sauce","onion"]),
                ("Tuna Melt","American","Toasted sandwich with tuna and cheese.",["tuna","bread","cheese","onion","butter"]),
                ("Turkey Chili","American","Hearty bean chili with ground turkey.",["turkey","beans","onion","tomato","chili powder"]),
                ("Chicken Caesar Wrap","American","Grilled chicken with crunchy lettuce.",["chicken","lettuce","wrap","parmesan","caesar dressing"]),
                ("Mac & Cheese with Broccoli","American","Creamy pasta with veg boost.",["pasta","cheese","milk","broccoli","butter"]),
            ],
            "Italian":[
                ("Tomato Basil Pasta","Italian","Simple, fragrant pasta.",["pasta","tomato","basil","garlic","olive oil"]),
                ("Garlic Chicken Pasta","Italian","Garlicky chicken tossed with pasta.",["chicken","pasta","garlic","tomato","olive oil"]),
                ("Penne Arrabbiata","Italian","Spicy tomato pasta.",["pasta","tomato","chili","garlic","olive oil"]),
                ("Minestrone","Italian","Veggie bean soup.",["beans","tomato","pasta","carrot","celery"]),
                ("Bruschetta Toasts","Italian","Tomato-garlic on crisp bread.",["bread","tomato","garlic","basil","olive oil"]),
            ],
            "Indian":[
                ("Chicken Curry","Indian","Chicken in spiced onion‑tomato gravy.",["chicken","onion","tomato","oil","garam masala"]),
                ("Chana Masala","Indian","Tangy chickpea curry.",["chickpeas","onion","tomato","garam masala","oil"]),
                ("Palak Paneer","Indian","Paneer in spinach sauce.",["paneer","spinach","onion","tomato","garlic"]),
                ("Aloo Paratha","Indian","Stuffed potato flatbread.",["potato","wheat flour","chili","ghee","salt"]),
                ("Masala Omelette","Indian","Spiced onion‑tomato omelette.",["eggs","onion","tomato","chili","salt"]),
            ],
            "Mediterranean":[
                ("Greek Salad with Chicken","Mediterranean","Fresh salad with feta and olives.",["chicken","cucumber","tomato","feta","olive"]),
                ("Shakshuka","Mediterranean","Eggs poached in spicy tomato sauce.",["eggs","tomato","onion","pepper","garlic"]),
                ("Hummus Veggie Wrap","Mediterranean","Creamy hummus with crisp veg.",["tortilla","hummus","cucumber","tomato","lettuce"]),
                ("Lemon Herb Couscous","Mediterranean","Light herby grains.",["couscous","lemon","olive oil","parsley"]),
                ("Falafel Bowl","Mediterranean","Crispy chickpeas with salad.",["chickpeas","onion","garlic","lettuce","tahini"]),
            ],
            "Mexican":[
                ("Chicken Tacos","Mexican","Juicy chicken with salsa.",["chicken","tortilla","onion","tomato","chili"]),
                ("Veggie Quesadillas","Mexican","Cheesy veg filling.",["tortilla","cheese","onion","pepper","corn"]),
                ("Chilaquiles","Mexican","Salsa‑soaked chips with egg.",["tortilla chips","tomato","chili","egg","onion"]),
                ("Chicken Enchiladas","Mexican","Rolled tortillas in sauce.",["chicken","tortilla","cheese","tomato","chili"]),
                ("Mexican Rice & Beans","Mexican","Comforting and filling.",["rice","beans","onion","tomato","cumin"]),
            ],
            "Other":[
                ("Teriyaki Chicken Bowl","Other","Sweet‑savory rice bowl.",["chicken","soy sauce","rice","garlic","sugar"]),
                ("Thai Basil Chicken","Other","Spicy fragrant stir‑fry.",["chicken","basil","chili","garlic","soy sauce"]),
                ("Garlic Fried Rice","Other","Quick garlicky rice.",["rice","garlic","egg","spring onion","oil"]),
                ("Veg Stir‑Fry Noodles","Other","Colorful wok noodles.",["noodles","soy sauce","onion","carrot","capsicum"]),
                ("Tofu & Veg Stir‑Fry","Other","Crisp tofu with veggies.",["tofu","broccoli","soy sauce","garlic","sesame"]),
            ]
        }
        def pack(items):
            return {"dishes":[{"name":n,"cuisine":c,"shortDescription":d,"requiredIngredients":req} for (n,c,d,req) in items]}
        if cuisine == "All":
            sample = [fallback_map["Indian"][0], fallback_map["Italian"][0], fallback_map["Mexican"][0], fallback_map["American"][0], fallback_map["Mediterranean"][0]]
            return jsonify(pack(sample))
        return jsonify(pack(fallback_map.get(cuisine, fallback_map["Other"])[:5]))

@app.route('/api/recipe', methods=['POST'])
def recipe():
    data = request.get_json(force=True)
    dish = (data.get('dish') or '').strip()
    have = [s.strip().lower() for s in data.get('ingredients_you_have', []) if isinstance(s, str) and s.strip()]
    client_keys = data.get('client_keys', {})

    if not dish:
        return jsonify({"error":"Missing dish name"}), 400

    system = """You are a friendly recipe assistant for home cooks.
Return ONLY valid JSON: {"ingredients":[str,...],"steps":[str,...],"time":str,"servings":str}.
Keep steps short and numbered in spirit. Use SI or common Indian measures.
Incorporate pantry items if provided."""

    user = f"Dish: {dish}. Pantry I have: {', '.join(have)}. Give a foolproof step-by-step recipe JSON."

    try:
        result = call_ai_json(user, system, client_keys)
        if not isinstance(result, dict) or "steps" not in result or "ingredients" not in result:
            raise ValueError("Invalid AI JSON")
        result.setdefault("_meta", {})["fallbackUsed"] = False
        return jsonify(result)
    except Exception as e:
        log.warning("Recipe error -> fallback. %s", e)
        fake = {
            "ingredients":[f"{dish} base ingredient 1", f"{dish} base ingredient 2"],
            "steps":[
                f"Prep for {dish}.",
                "Heat pan and cook aromatics.",
                "Add main items, season, and cook until done.",
                "Adjust salt, garnish, and serve."
            ],
            "time":"30–40 mins",
            "servings":"2",
            "_meta":{"fallbackUsed": True}
        }
        return jsonify(fake)
@app.route('/api/workout', methods=['POST'])
def api_workout():
    data = request.get_json(force=True)
    time_minutes = int(data.get('time_minutes') or 30)
    focus = data.get('focus') or ["Full body"]
    client_keys = data.get('client_keys', {})

    system = """You are FlexValet, an expert home-workout coach.
Return ONLY valid JSON with this structure:
{
  "title": str,
  "time_minutes": int,
  "focus": [str,...],
  "equipment": [str],              # prefer Bodyweight unless user says otherwise
  "blocks": [
    { "name": str, "duration_min": int,
      "exercises": [
        { "name": str, "type": "reps|time",
          "prescription": str,      # e.g., "3 sets x 12 reps" or "3 rounds x 40s on / 20s off"
          "instructions": str       # clear, safe, beginner–intermediate-friendly
        }
      ]
    }
  ],
  "cooldown": [
    { "name": str, "duration": str, "instructions": str }
  ]
}
Rules:
- Design a practical, safe, bodyweight-friendly plan for at-home training.
- Keep total time close to the requested time.
- Include a short warm-up inside the first block, and a short cooldown at the end.
- Use simple movements (e.g., squats, push-ups, lunges, glute bridges, planks, hollow holds, superman, shoulder taps, etc.).
- Avoid equipment unless it’s very common (yoga mat/chair)."""

    user = f"""User time: {time_minutes} minutes.
Focus areas: {', '.join(focus)}.
Fitness level: beginner–intermediate.
Create the plan JSON now."""

    try:
        # Reuse your helper that picks OpenAI/OpenRouter
        result = call_ai_json(user, system, client_keys)
        if not isinstance(result, dict) or "blocks" not in result:
            raise ValueError("Invalid JSON from model")
        # sanity defaults
        result.setdefault("title", "FlexValet Home Session")
        result.setdefault("time_minutes", time_minutes)
        result.setdefault("focus", focus)
        result.setdefault("equipment", ["Bodyweight"])
        result.setdefault("cooldown", [])
        return jsonify(result)
    except Exception as e:
        # robust fallback (keeps UI working even if key/rate-limit errors)
        warmup = {
            "name": "Warm-up",
            "duration_min": 5,
            "exercises": [
                {"name":"March in place","type":"time","prescription":"2 min","instructions":"Light pace, arms swinging."},
                {"name":"World’s greatest stretch","type":"time","prescription":"1 min","instructions":"Alternate sides."},
                {"name":"Arm circles + hip circles","type":"time","prescription":"2 min","instructions":"Small to big circles."},
            ],
        }
        main = {
            "name": "Main set",
            "duration_min": max(10, time_minutes-10),
            "exercises": [
                {"name":"Bodyweight squats","type":"reps","prescription":"3 x 12","instructions":"Heels down, chest tall."},
                {"name":"Push-ups (knees if needed)","type":"reps","prescription":"3 x 8–12","instructions":"Elbows ~45°, core tight."},
                {"name":"Glute bridge","type":"reps","prescription":"3 x 12","instructions":"Squeeze at top for 1s."},
                {"name":"Plank","type":"time","prescription":"3 x 30–45s","instructions":"Neutral spine, steady breathing."},
            ],
        }
        cooldown = [
            {"name":"Hamstring stretch","duration":"45s/side","instructions":"Back straight, hinge from hips."},
            {"name":"Chest doorway stretch","duration":"45s","instructions":"Gentle pressure, breathe slow."},
            {"name":"Child’s pose","duration":"60s","instructions":"Relax shoulders & hips."},
        ]
        return jsonify({
            "title":"FlexValet (fallback plan)",
            "time_minutes": time_minutes,
            "focus": focus,
            "equipment": ["Bodyweight"],
            "blocks":[warmup, main],
            "cooldown": cooldown,
            "_meta":{"fallbackUsed": True, "error": str(e)}
        })

def _gen_openrouter_image(prompt: str, key: str, model: str = None, size: str = "1024x768") -> bytes:
    """
    Calls OpenRouter's image API and returns raw image bytes.
    """
    if not model:
        model = os.getenv("OPENROUTER_IMAGE_MODEL", "stabilityai/sdxl")

    r = requests.post(
        "https://openrouter.ai/api/v1/images",
        headers={
            "Authorization": f"Bearer {key}",
            "HTTP-Referer": "http://localhost",
            "X-Title": "Butler.AI",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "prompt": prompt,
            "size": size,
            "n": 1
        },
        timeout=120
    )
    r.raise_for_status()
    js = r.json()

    # OpenRouter mirrors OpenAI's image format: data[0].b64_json
    b64 = None
    if isinstance(js, dict) and "data" in js and js["data"]:
        first = js["data"][0] or {}
        b64 = first.get("b64_json") or first.get("b64")  # try both keys

    if not b64:
        raise RuntimeError("Image generation returned no b64 data")

    return base64.b64decode(b64)


@app.route("/api/butler_image", methods=["POST"])
def api_butler_image():
    """
    Generates a realistic butler image once and saves it as /butler.jpg
    Returns: {"url": "/butler.jpg"} on success.
    """
    data = request.get_json(silent=True) or {}
    client_keys = data.get("client_keys") or {}
    key = client_keys.get("openrouter") or os.getenv("OPENROUTER_API_KEY", "").strip()
    if not key:
        return jsonify({"error": "OpenRouter key missing"}), 400

    prompt = (
        "A highly realistic, professional photograph of a classy male butler wearing a black tuxedo, "
        "white gloves, holding a silver tray; soft studio lighting, shallow depth of field, "
        "elegant background, natural skin tones, 85mm portrait look."
    )

    try:
        img_bytes = _gen_openrouter_image(prompt, key)
        # Save at the project root (your Flask static folder = '.')
        out_path = os.path.join(app.static_folder, "butler.jpg")
        with open(out_path, "wb") as f:
            f.write(img_bytes)
        return jsonify({"ok": True, "url": "/butler.jpg"})
    except Exception as e:
        # Graceful fallback: the front-end will show a stock image instead
        return jsonify({"ok": False, "error": str(e)}), 500

@app.route('/api/trip', methods=['POST'])
def api_trip():
    data = request.get_json(force=True)
    destination = (data.get('destination') or '').strip()
    days = int(data.get('days') or 3)
    budget = (data.get('budget') or 'mid').strip()  # budget | mid | lux
    client_keys = data.get('client_keys', {})

    if not destination:
        return jsonify({"error":"Missing destination"}), 400

    budget_label = {
        "budget":"Budget / Backpacker",
        "mid":"Comfort / Mid-range",
        "lux":"Premium / Luxury"
    }.get(budget, "Comfort / Mid-range")

    # Enforce day-by-day with time-of-day + duration; include TripAdvisor links.
    system = """You are RoamCrafter, an expert AI trip planner.
Return ONLY valid JSON with this structure:
{
  "title": str,                     // e.g., "3-day trip to Kyoto"
  "destination": str,
  "days": int,
  "budget": "budget|mid|lux",
  "budgetLabel": str,
  "overview": str,                  // 1–3 sentences summary of the trip vibe
  "daily_plan": [
    { "day": 1, "title": str,
      "activities": [
        { "name": str,
          "summary": str,
          "time_of_day": "Morning|Midday|Afternoon|Evening|Night",
          "duration_hours": number, // e.g., 1.5, 2, 3
          "tripadvisor_url": str|null
        }
      ]
    }
  ],
  "attractions": [
    { "name": str, "summary": str, "tripadvisor_url": str|null }
  ],
  "stays": [
    { "name": str, "type": "hotel|hostel|homestay|bnb|resort",
      "area": str, "rough_price_per_night": str,
      "why": str, "tripadvisor_url": str|null, "booking_url": str|null }
  ]
}
Rules:
- Build a realistic itinerary for each day. 3–5 activities/day max. Each activity MUST have time_of_day and duration_hours.
- Keep total per day around usable hours (6–9 hrs of sightseeing excluding meals).
- Prefer well-known, geographically sensible sights. Add 1 local/hidden gem if time allows.
- Include TripAdvisor links where known; otherwise leave null.
- Stays MUST match the budget tier. Avoid hallucinated addresses; link to TripAdvisor/booking pages when you can.
- Keep summaries concise and specific to the destination."""

    user = f"""Destination: {destination}
Days: {days}
Budget tier: {budget} ({budget_label})
Create the JSON now."""

    try:
        result = call_ai_json(user, system, client_keys)
        if not isinstance(result, dict) or "daily_plan" not in result:
            raise ValueError("Invalid JSON from model")
        # Fill defaults/sanity
        result.setdefault("title", f"{days}-day trip to {destination}")
        result.setdefault("destination", destination)
        result.setdefault("days", days)
        result.setdefault("budget", budget)
        result.setdefault("budgetLabel", budget_label)
        result.setdefault("overview", "")
        result.setdefault("attractions", [])
        result.setdefault("stays", [])
        return jsonify(result)
    except Exception as e:
        # Minimal fallback to keep UI alive
        fallback = {
            "title": f"{days}-day trip to {destination}",
            "destination": destination,
            "days": days,
            "budget": budget,
            "budgetLabel": budget_label,
            "overview": f"A compact {days}-day introduction to {destination}, balancing classic highlights with downtime.",
            "daily_plan": [
                {"day":1,"title":"Day 1 — City Core","activities":[
                    {"name":"Historic Center Walk","summary":"Orientation walk through the old town.","time_of_day":"Morning","duration_hours":2.0,"tripadvisor_url": None},
                    {"name":"City Museum","summary":"Highlights of local culture and history.","time_of_day":"Afternoon","duration_hours":2.0,"tripadvisor_url": None},
                    {"name":"Riverside Stroll","summary":"Easy walk for sunset photos.","time_of_day":"Evening","duration_hours":1.0,"tripadvisor_url": None}
                ]},
                {"day":2,"title":"Day 2 — Landmarks & Views","activities":[
                    {"name":"Iconic Landmark","summary":"Arrive early to beat crowds.","time_of_day":"Morning","duration_hours":2.5,"tripadvisor_url": None},
                    {"name":"Hilltop Viewpoint","summary":"Panoramic city views.","time_of_day":"Afternoon","duration_hours":1.5,"tripadvisor_url": None}
                ]},
                {"day":3,"title":"Day 3 — Markets & Food","activities":[
                    {"name":"Local Market","summary":"Street snacks and souvenirs.","time_of_day":"Morning","duration_hours":2.0,"tripadvisor_url": None},
                    {"name":"Food Street","summary":"Taste regional specialties.","time_of_day":"Evening","duration_hours":2.0,"tripadvisor_url": None}
                ]}
            ][:days],
            "attractions":[
                {"name":"Top Attraction","summary":"Signature sight with rich history.","tripadvisor_url": None},
                {"name":"Waterfront Promenade","summary":"Relaxed walk with cafés and views.","tripadvisor_url": None}
            ],
            "stays":[
                {"name":"Central Budget Stay","type":"hostel","area":"City Center","rough_price_per_night":"₹1500–2500","why":"Walkable base for sights and food.","tripadvisor_url": None,"booking_url": None},
                {"name":"Comfort Hotel","type":"hotel","area":"Downtown","rough_price_per_night":"₹4000–7000","why":"Good value, breakfast included.","tripadvisor_url": None,"booking_url": None},
                {"name":"Premium Boutique","type":"hotel","area":"Heritage Quarter","rough_price_per_night":"₹12000+","why":"Stylish stay with great service.","tripadvisor_url": None,"booking_url": None}
            ],
            "_meta":{"fallbackUsed": True, "error": str(e)}
        }
        return jsonify(fallback)

@app.route('/api/ta_image', methods=['POST'])
def api_ta_image():
    """
    Given a TripAdvisor URL, fetches the page and returns og:image (if any).
    Payload: {"tripadvisor_url": "..."}
    Returns: {"image_url": "..."} or {"image_url": null}
    """
    data = request.get_json(silent=True) or {}
    u = (data.get('tripadvisor_url') or '').strip()
    if not u:
        return jsonify({"image_url": None})
    try:
        # Only allow http(s) and host containing 'tripadvisor'
        parsed = urlparse(u)
        if parsed.scheme not in ('http','https') or 'tripadvisor' not in parsed.netloc.lower():
            return jsonify({"image_url": None})
        r = requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        r.raise_for_status()
        html = r.text
        # Try open-graph image
        m = re.search(r'<meta[^>]+property=["\\\']og:image["\\\'][^>]+content=["\\\']([^"\\\']+)["\\\']', html, flags=re.I)
        if m:
            return jsonify({"image_url": m.group(1)})
        # Try name="og:image"
        m2 = re.search(r'<meta[^>]+name=["\\\']og:image["\\\'][^>]+content=["\\\']([^"\\\']+)["\\\']', html, flags=re.I)
        if m2:
            return jsonify({"image_url": m2.group(1)})
        return jsonify({"image_url": None})
    except Exception:
        return jsonify({"image_url": None})


if __name__ == '__main__':
    port = int(os.getenv('PORT', '5000'))
    app.run(host='0.0.0.0', port=port, debug=True)

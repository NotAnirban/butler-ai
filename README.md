# Buildr.AI

Your helpful AI butler with three modules:

- **CookMate** — suggest dishes from ingredients, generate steps, and link to Indian grocery apps (Blinkit, Instamart, BigBasket, Zepto). Missing-ingredient chips show brands (Tata Salt, Amul, Catch Masalas).
- **FlexValet** — home workout planner. Pick time and focus; get a dynamic, AI-created plan. Includes hydration/nutrition sponsor banners.
- **RoamCrafter** — trip planner. Enter destination, days, and budget; get a day-by-day itinerary with time-of-day, durations, TripAdvisor links, images, and places to stay.

## Run locally

```bash
# 1) clone the repo
git clone https://github.com/<your-username>/buildr-ai.git
cd buildr-ai

# 2) create and activate a python venv (Windows)
python -m venv .venv
.venv\Scripts\activate

# 3) install deps
pip install -r requirements.txt

# 4) run
python server.py

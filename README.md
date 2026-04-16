# Grocery Planner App

Weekly grocery planner with recipe parsing, ingredient scaling, pantry tracking, and SMS review via Twilio.

---

## How It Works

1. **Set your staples** — items you buy every week regardless of meals
2. **Track your pantry** — mark items you already have at home (they'll be skipped)
3. **Plan your week** — paste recipe URLs or text, set how many people and days
4. **Generate your list** — the app scales, merges, and deduplicates everything
5. **Review via SMS** — receive a text, reply to edit ("remove milk", "add oat milk"), confirm when ready
6. **Copy to Amazon** — paste the formatted list into Amazon Fresh / Whole Foods

---

## Project Structure

```
GroceryApp/
├── backend/
│   ├── main.py                   # FastAPI app entry point
│   ├── database.py               # SQLite setup
│   ├── models.py                 # Pydantic request/response models
│   ├── requirements.txt
│   ├── .env.example              # ← copy to .env and fill in your keys
│   ├── routes/
│   │   ├── staples.py            # CRUD for weekly staples
│   │   ├── pantry.py             # Track items you already have
│   │   ├── recipes.py            # Parse recipe URLs / text
│   │   ├── list_gen.py           # Generate the merged grocery list
│   │   └── sms.py                # Twilio SMS webhook
│   └── services/
│       ├── openai_service.py     # Recipe parsing + SMS command interpretation
│       ├── twilio_service.py     # Send SMS
│       └── list_builder.py       # Merge/deduplicate/scale logic
└── frontend/
    ├── index.html                # Full PWA (add to iPhone home screen)
    └── manifest.json             # PWA metadata
```

---

## Setup — Step by Step

### 1. Get your API keys

| Service | Where to get it | Cost |
|---------|----------------|------|
| OpenAI  | platform.openai.com → API Keys | ~$0.01/week at this usage |
| Twilio  | console.twilio.com → Get a number | ~$1.15/mo for a phone number |

### 2. Set up the backend

```bash
cd backend

# Copy the example env file
cp .env.example .env

# Fill in your keys in .env (use a text editor — NOT a terminal echo command)
# OPENAI_API_KEY, TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN,
# TWILIO_PHONE_NUMBER, YOUR_PHONE_NUMBER

# Install dependencies
pip install -r requirements.txt

# Run locally to test
uvicorn main:app --reload
```

The API will be live at http://localhost:8000. Open http://localhost:8000/docs to see all endpoints.

### 3. Configure Twilio webhook

For SMS replies to work, Twilio needs to call your backend when you text back.

1. Deploy your backend (see Deployment below)
2. In the Twilio console → Phone Numbers → your number → Messaging
3. Set the **"A message comes in"** webhook URL to:
   `https://YOUR-BACKEND-URL/sms/webhook`
   Method: `HTTP POST`

### 4. Set up the frontend

Update the API URL in `frontend/index.html`:

```javascript
// Line ~200 — change this to your deployed backend URL
const API = "https://YOUR-BACKEND-URL.railway.app";
```

Then deploy the frontend (see below) or just open index.html in your browser for local testing.

### 5. Add to iPhone home screen

1. Open the deployed frontend URL in Safari on your iPhone
2. Tap the Share button (box with arrow)
3. Tap "Add to Home Screen"
4. Name it "Groceries" → Add

---

## Deployment (free or near-free)

### Backend → Railway

1. Go to railway.app → New Project → Deploy from GitHub
2. Connect this repo, select the `backend/` folder
3. Add environment variables from your `.env` file (never commit the .env itself)
4. Railway will auto-detect Python and deploy

### Frontend → Vercel

1. Go to vercel.com → New Project → Import GitHub repo
2. Set the root directory to `frontend/`
3. Deploy — done. You get a free HTTPS URL.

---

## Weekly Workflow

**Every week:**
1. Open the app → Planner tab
2. Add your meals for the week (paste URLs or text, set servings + days)
3. Tap "Generate My Grocery List"
4. You'll receive an SMS with the full list
5. Text back any edits: `remove milk`, `add sparkling water 2 bottles`, etc.
6. Text `confirm` when the list looks good
7. Go to My List tab → Copy List → paste into Amazon Fresh

---

## SMS Commands

| You text | What happens |
|----------|-------------|
| `remove milk` | Removes milk from the list |
| `add oat milk, 1 gallon` | Adds oat milk to the list |
| `change chicken to 3 lbs` | Updates chicken quantity |
| `confirm` | Marks list as confirmed, sends Amazon-formatted version |
| `resend` | Sends the current list again |

---

## Notes & Limitations

- **Amazon ordering**: Amazon does not have a public API for adding items to a Whole Foods cart. The app generates a clean, copy-paste-ready list. The copy-to-cart step is manual but fast.
- **Recipe scraping**: The app uses `recipe-scrapers` for structured sites (AllRecipes, NYT Cooking, etc.) and falls back to GPT for others. Paywalled recipes (NYT Cooking requires login) won't scrape automatically — paste the ingredient list instead.
- **Ingredient unit merging**: The app sums quantities only when units match exactly. If a recipe calls for "1 cup olive oil" and another for "2 tbsp olive oil", they'll both appear separately. This is by design to avoid incorrect math.

# BioSignal Lab

Flask site: upload ECG/PPG CSV -> filtering, R-peak detection, HRV metrics. Free tier + Stripe Pro plan.

## Run locally (VS Code terminal)
    python -m venv venv
    venv\Scripts\activate          (Windows)   |   source venv/bin/activate  (Mac/Linux)
    pip install -r requirements.txt
    python app.py                  -> http://127.0.0.1:5000

## Stripe test mode (free)
1. Create a Stripe account, stay in Test mode.
2. Products -> add "Pro" $19/month recurring -> copy the Price ID.
3. Set env vars: STRIPE_SECRET_KEY, STRIPE_PRICE_ID, STRIPE_WEBHOOK_SECRET, SECRET_KEY
4. Locally: install Stripe CLI, run `stripe listen --forward-to localhost:5000/webhook`
   and use the whsec_ it prints as STRIPE_WEBHOOK_SECRET.
5. Pay with test card 4242 4242 4242 4242.

## Deploy free (Render)
Push to GitHub -> Render "New Web Service" -> Build: `pip install -r requirements.txt`
Start: `gunicorn app:app` -> add the env vars above. Add the live /webhook URL in Stripe.
Note: free-tier disk resets, so use Render's free Postgres or Supabase for a persistent DB if you go beyond a demo.

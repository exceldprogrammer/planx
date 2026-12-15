# Putting planx live

Everything here is free to start. Do the steps in order; each one takes 5 to 15 minutes.
Never paste a key or password into a chat, an email, or GitHub. Keys only go into the **Render dashboard**
(and one into GitHub's **Secrets** page).

## The accounts you need

| # | Service | What it's for | Sign up | Cost |
|---|---|---|---|---|
| 1 | **Neon** | The database (users, goals, streaks) | [neon.tech](https://neon.tech) | Free (0.5 GB) |
| 2 | **Render** | Runs the planx server and gives it a web address | [render.com](https://render.com) (sign up with GitHub) | Free (sleeps when idle) |
| 3 | **Google AI Studio** | Free Gemini key for AI plans | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) (your Google account) | Free tier |
| 4 | **Google Cloud** | "Continue with Google" and Google Calendar | [console.cloud.google.com](https://console.cloud.google.com) (your Google account) | Free |
| 5 | **Paystack** | Payments for Pro and restore packs | [paystack.com](https://paystack.com) | Free; 1.5% + ₦100 per local payment |
| 6 | *Optional:* **Resend** | Password-reset and reminder emails | [resend.com](https://resend.com) | Free (3,000 emails a month), needs a domain name |

You already have **GitHub** (the code is there).

---

## 1. Database: Neon

1. Sign up at neon.tech and create a project called `planx`. Pick the region **AWS Europe (Frankfurt)**,
   the closest to Nigeria.
2. On the project dashboard, click **Connect** and copy the connection string. It looks like
   `postgresql://user:password@ep-xxx.eu-central-1.aws.neon.tech/neondb?sslmode=require`.
   Keep it private. You'll paste it into Render in step 2.

## 2. Server: Render

1. Sign up at render.com with your GitHub account and allow it to see the `planx` repo.
2. Click **New → Blueprint**, pick `exceldprogrammer/planx`, and click **Apply**. Render reads `render.yaml`.
3. It asks for the values marked secret. For now fill in only:
   - `PLANX_DATABASE_URL`: the Neon string from step 1
   - `PLANX_PUBLIC_URL`: `https://planx.onrender.com` (if Render gives your service a different address, come
     back and change this to match)
   - `PLANX_GEMINI_API_KEY`: your key from aistudio.google.com/apikey
   Leave the rest empty. Those features stay hidden until you add them.
4. Wait for the first deploy (about 5 minutes), then open your address. You should see the planx welcome screen.
   Sign up and create a goal to check that it works.

> The free server sleeps after 15 minutes without visitors, so the first visit after a break takes about 30 to 60
> seconds. Render's $7/month plan removes this. Worth it once you have paying users.

## 3. Reminders: switch on the free scheduler

1. In Render, open the planx service → **Environment**, and reveal and copy `PLANX_CRON_SECRET` (Render made it for you).
2. In GitHub, open the repo → **Settings → Secrets and variables → Actions**:
   - **Secrets** tab → New secret: name `PLANX_CRON_SECRET`, value: what you copied.
   - **Variables** tab → New variable: name `PLANX_URL`, value: your planx address (no slash at the end).
3. Go to **Actions → Send reminders → Run workflow** once to test. It should finish green.

Push notifications need no keys: planx creates its own on first start.

## 4. Google sign-in and Calendar: Google Cloud

1. At console.cloud.google.com, create a project called `planx`.
2. **APIs & Services → Library**: search **Google Calendar API** and click **Enable**.
3. **APIs & Services → OAuth consent screen** (also called "Google Auth Platform"):
   - User type **External**, app name `planx`, your support email, and your planx address as the home page.
   - Scopes: add `openid`, `email`, `profile` and `https://www.googleapis.com/auth/calendar.app.created`.
   - Test users: add your own Gmail and any friends testing with you.
4. **Credentials → Create credentials → OAuth client ID** → type **Web application**:
   - Authorized redirect URI: `https://YOUR-ADDRESS/api/auth/google/callback`
   - Copy the **Client ID** and **Client secret** into Render as `PLANX_GOOGLE_CLIENT_ID` and `PLANX_GOOGLE_CLIENT_SECRET`.
5. Render redeploys automatically. "Continue with Google" and "Connect Google Calendar" now appear.

> Plain Google sign-in works for everyone straight away. The **Calendar** permission is a "sensitive" scope, so while the
> app is in Testing only your listed test users (up to 100) can connect a calendar. When you're ready for everyone, click
> **Publish app** and submit it for Google's verification (free; it needs a privacy policy page and takes a few days to weeks).

## 5. Payments: Paystack

Start in **Test mode**. You can do all of this before your business is verified.

1. Sign up at paystack.com.
2. **Products → Plans** (or Subscriptions → Plans): create two plans:
   - `planx Pro Monthly`: ₦2,500, interval **Monthly**
   - `planx Pro Yearly`: ₦20,000, interval **Annually**
   Copy each **plan code** (starts with `PLN_`).
3. **Settings → API Keys & Webhooks**:
   - Copy the **Test Secret Key** (`sk_test_...`).
   - Set **Test Webhook URL** to `https://YOUR-ADDRESS/api/webhooks/paystack`.
4. In Render, set `PLANX_PAYSTACK_SECRET_KEY`, `PLANX_PAYSTACK_PLAN_MONTHLY` and `PLANX_PAYSTACK_PLAN_YEARLY`.
5. In planx, open **Settings → Free · Upgrade** and buy Pro with Paystack's test card (shown on their checkout page).
   You should come back to "Payment received" with Pro switched on.

**Going live with real money:** finish Paystack's activation (ID, BVN, bank account; individuals can start as a
"starter business"). Then switch to **Live mode**, create the same two plans again in live mode, set the **Live**
webhook URL, and replace the three values in Render with the live key and live plan codes.

> Prices are settings, not code: `PLANX_PRICE_MONTHLY_KOBO` (default 250000 = ₦2,500), `PLANX_PRICE_YEARLY_KOBO`,
> `PLANX_PRICE_RESTORE_PACK_KOBO`. If you change them, change the Paystack plans to match.

## 6. Optional: email with Resend

Without email, planx works fine, but people who forget their password can only get back in through "Continue with Google",
and there's no email nudge. To add it:

1. Buy a domain (for example from Namecheap or a Nigerian registrar, about $10 a year) and sign up at resend.com.
2. Add your domain in Resend and copy the DNS records it gives you into your domain settings.
3. Create an API key and set `PLANX_RESEND_API_KEY` in Render, plus `PLANX_EMAIL_FROM`, for example
   `planx <hello@yourdomain.com>`.

A domain also lets you give planx a nicer address than `onrender.com`: add it under the Render service's **Custom Domains**,
then update `PLANX_PUBLIC_URL`, the Google redirect URI, and the Paystack webhook URL.

## Launch checklist

- [ ] Sign up on your phone, then **Add to Home Screen** (iPhone: Share → Add to Home Screen; Android: menu → Install app)
- [ ] Settings → turn on notifications → a test notification arrives
- [ ] Set a goal and tick today's tasks → the streak shows 1
- [ ] Connect Google Calendar → a "planx" calendar appears with your tasks
- [ ] Test payment in Paystack test mode → Pro switches on
- [ ] GitHub → Actions → "Send reminders" runs green every 30 minutes

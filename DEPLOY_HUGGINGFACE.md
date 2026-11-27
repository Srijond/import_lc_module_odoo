# Free Demo Deployment: Hugging Face Spaces + Neon.tech (No Card Required)

Host a live, 24/7 **Odoo 20 + Import & LC (`lc_flow`)** demo site for free without any dual-currency/credit card.

---

## Step 1: Create Free PostgreSQL on Neon.tech (No Card)

1. Go to [https://neon.tech](https://neon.tech) and sign up with **GitHub**.
2. Create a new project (e.g. `lc-flow-demo`, region: Singapore or Frankfurt).
3. Copy your **Connection String** (looks like):
   ```text
   postgresql://neondb_owner:xxxxx@ep-xxxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require
   ```
   *(Make sure it includes `?sslmode=require`.)*

---

## Step 2: Create a Free Docker Space on Hugging Face (No Card)

1. Go to [https://huggingface.co/new-space](https://huggingface.co/new-space).
2. Fill in:
   - **Space name:** `lc-flow-demo`
   - **SDK:** **Docker** → **Blank**
   - **Hardware:** **CPU basic · 2 vCPU · 16 GB · FREE**
   - **Visibility:** Public (or Private)
3. Click **Create Space**.

---

## Step 3: Add `DATABASE_URL` in Space Secrets

1. Inside your Hugging Face Space, go to **Settings → Variables and secrets**.
2. Under **Secrets**, click **New secret**:
   - **Name:** `DATABASE_URL`
   - **Value:** Paste your Neon.tech PostgreSQL connection string from Step 1.
3. *(Optional)* Add a Variable `AUTO_UPGRADE_LC_FLOW` = `true` if you push future updates and want automatic module upgrades on restart.

---

## Step 4: Push `lc_flow` Repo to Hugging Face Space

Clone your Hugging Face Space locally and copy/push the contents of this repository into it:

```bash
# 1. Clone your Hugging Face Space
git clone https://huggingface.co/spaces/<YOUR_HF_USERNAME>/lc-flow-demo
cd lc-flow-demo

# 2. Pull this module into the Space
git remote add lc_flow https://github.com/Srijond/import_lc_module_odoo.git
git pull lc_flow master --allow-unrelated-histories
```

Make sure the top of Hugging Face Space's `README.md` has these YAML lines (Hugging Face requires `app_port: 7860`):

```yaml
---
title: Import & LC Demo (Odoo 20)
emoji: 🚢
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
---
```

Then push to Hugging Face:

```bash
git add .
git commit -m "Deploy Odoo 20 Import & LC Demo"
git push
```

---

## Step 5: Wait for First Build & Login

1. Hugging Face will build the Docker image (~4–6 minutes on first build) and automatically initialize `base` + `lc_flow` in your Neon database!
2. Once the Space shows **Running**, open your live demo URL:
   `https://<YOUR_HF_USERNAME>-lc-flow-demo.hf.space`
3. **Default Login:**
   - **Email:** `admin`
   - **Password:** `admin`
   *(Change the admin password immediately after logging in via Preferences / Users!)*

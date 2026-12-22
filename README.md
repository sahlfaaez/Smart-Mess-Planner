# Smart Mess Planner

A full-stack hostel meal planning and food waste tracking web application built with **Python Flask**, **HTML5/CSS3/JavaScript**, **Supabase (PostgreSQL)**, and ready for **GitHub** and **Vercel** deployment.

## Features

- **Student & Cook Registration** — Separate registration pages with full validation, unique roll numbers, confirm-password checks, and securely hashed passwords (`Werkzeug`).
- **Unified Login & Role-Based Routing** — One login page (Roll Number, Class, Password) redirecting to the Student or Cook Dashboard with protected sessions and CSRF validation.
- **Student Dashboard** — Independent Breakfast, Lunch, and Dinner cards with:
  - `YES` / `NO` meal availability per date
  - Selection from the cook's 4 food options when `YES`
  - Absence reason input when `NO`
  - 5-star rating and written feedback per meal
- **Cook Dashboard** — Complete kitchen controls:
  - Manage and update exactly 4 food options per meal
  - Live count of students who marked themselves available per meal & date
  - Enter actual students who ate, plates prepared, and plates wasted (with automatic `Plates Used = Plates Prepared - Plates Wasted` calculation)
  - View student reviews filtered by Breakfast, Lunch, and Dinner

## Project Structure

```
project/
├── api/
│   └── index.py               # Vercel Python serverless entry point
├── database/
│   └── schema.sql             # Complete Supabase PostgreSQL schema + RLS
├── static/
│   ├── css/
│   │   └── style.css          # Navy, soft white, lavender & teal UI + 3D animations
│   ├── js/
│   │   └── main.js            # Interactive toggles, star ratings, calc preview
│   └── images/
├── templates/
│   ├── base.html
│   ├── login.html
│   ├── student_register.html
│   ├── cook_register.html
│   ├── student_dashboard.html
│   └── cook_dashboard.html
├── .env.example
├── .gitignore
├── app.py
├── config.py
├── requirements.txt
├── vercel.json
└── README.md
```

## 1. Supabase Setup

1. Create a project at [supabase.com](https://supabase.com).
2. Open **SQL Editor → New Query** and run the full contents of [`database/schema.sql`](database/schema.sql).
3. In **Project Settings → API**, copy:
   - **Project URL** → `SUPABASE_URL`
   - **service_role secret key** → `SUPABASE_KEY` *(Keep strictly server-side in `.env` and Vercel Environment Variables — never expose it in frontend JavaScript.)*

## 2. Run Locally

```bash
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# Install dependencies:
pip install -r requirements.txt
# Configure environment variables:
copy .env.example .env
# Edit .env with your SUPABASE_URL, SUPABASE_KEY, and a strong SECRET_KEY
# Run the Flask app:
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

## 3. Environment Variables

| Variable | Description |
| --- | --- |
| `SUPABASE_URL` | Your Supabase project URL (`https://<id>.supabase.co`) |
| `SUPABASE_KEY` | Your Supabase `service_role` key (server-side only) |
| `SECRET_KEY` | Strong random string used to sign Flask sessions |
| `FLASK_ENV` | `development` locally, `production` on Vercel |

## 4. Deploy to Vercel

1. Push this repository to GitHub (`.env` is ignored via `.gitignore`).
2. Import the GitHub repository in [vercel.com](https://vercel.com).
3. Add the environment variables (`SUPABASE_URL`, `SUPABASE_KEY`, `SECRET_KEY`, `FLASK_ENV=production`) in Vercel Project Settings.
4. Click **Deploy**. `vercel.json` routes all requests through `api/index.py`.

# MyExpense Pro

A personal expense management web application built with Python and Flask.

## Overview

MyExpense Pro helps users manage their personal finances by tracking income and expenses, setting monthly budgets, and reviewing financial reports through a dashboard.

## Features

- User registration, login and logout
- Secure password hashing
- Income and expense management (CRUD)
- Monthly budget management
- Dashboard with financial summaries
- Transaction search and filtering
- Pagination
- Financial reports
- CSV export
- User-specific data isolation
- Form validation and CSRF protection
- Automated tests
- Database migrations

## Tech Stack

- Python
- Flask
- Flask-SQLAlchemy
- SQLAlchemy
- Flask-Login
- Flask-WTF
- Flask-Migrate
- SQLite (local development)
- HTML, CSS

## Local Setup

1. Clone the repository:

   ```bash
   git clone YOUR_GITHUB_REPOSITORY_URL
   cd MyExpense-Pro
   ```

2. Create a virtual environment:

   ```bash
   python -m venv .venv
   ```

3. Install dependencies:

   ```bash
   ./.venv/Scripts/python.exe -m pip install -r requirements.txt
   ```

4. Create your local environment file:

   ```bash
   cp .env.example .env
   ```

5. Configure the required environment variables in `.env`. Use a unique secret key and a local database URL.

6. Apply database migrations:

   ```bash
   ./.venv/Scripts/python.exe -m flask --app run db upgrade
   ```

7. Start the application:

   ```bash
   ./.venv/Scripts/python.exe run.py
   ```

8. Open `http://127.0.0.1:5000` in your browser.

## Run Tests

```bash
./.venv/Scripts/python.exe -m pytest -q
```

## Project Status

Currently under active development. Features, security, usability and deployment are being improved through testing and feedback.

## Security Notice

- Never commit `.env` or real credentials.
- Do not use production financial information for testing
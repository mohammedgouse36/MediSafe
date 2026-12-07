# MediSafe — Smart Medicine Inventory and Expiry Management System

MediSafe is a full-stack healthcare inventory web application built with **Django**, **MongoDB (PyMongo)**, **Bootstrap 5**, and **Chart.js**. It enables households and small medical inventory managers to organize medicine batches, compute shelf-life status automatically, record daily consumption with atomic stock deduction, and receive deduplicated alerts before medicines expire or run out.

---

## UN Sustainable Development Goals (SDG) Alignment

* **UN SDG 3 (Good Health & Well-being):** Prevents accidental consumption of expired medications by flagging expired batches immediately and blocking them from active consumption workflows.
* **UN SDG 12 (Responsible Consumption & Production):** Minimizes preventable medicine wastage through FEFO (First-Expired, First-Out) inventory sorting, accurate dose logging, and low-stock replenishment alerts.
* **UN SDG 13 (Climate Action):** Reduces chemical waste and unnecessary pharmaceutical manufacturing demand caused by unmonitored medicine spoilage.

---

## Architecture & Project Structure

```text
MediSafe/
├── manage.py
├── requirements.txt
├── Procfile
├── .env.example
├── config/                     # Django settings, WSGI/ASGI, root URLs
├── core/
│   ├── db/                     # MongoDB client singleton & compound indexes
│   ├── repositories/           # User, Medicine, Consumption, Notification data layers
│   ├── services/               # Auth, Expiry Engine, Inventory, Consumption, Dashboard, Alerts
│   ├── views/                  # HTML page controllers & JSON REST API endpoints
│   ├── decorators.py           # Session auth & strict user-ownership enforcement
│   ├── exceptions.py           # Standardized domain & HTTP error classes
│   ├── validators.py           # Input schema & date/quantity validation
│   └── urls.py                 # All 13 web routes & 14 REST API endpoints
├── static/
│   ├── css/styles.css          # Custom healthcare theme & status badges
│   └── js/                     # CSRF API client, Auth, Dashboard charts, Inventory, Consumption, Alerts
├── templates/                  # Master layout + all 13 HTML5/Bootstrap 5 pages
└── tests/                      # Automated unit, API, security, and end-to-end tests
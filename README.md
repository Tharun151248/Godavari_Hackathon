# Sahaya — Godavari Pushkaralu 2027

A dual-mode assistance platform for elderly and differently abled pilgrims across Ghats 101–625 in Rajamahendravaram.

## 1. Upload Directly to GitHub / GitHub Pages (Static Web Mode)
All HTML files (`index.html`, `user.html`, `admin.html`, `volunteer.html`), `style.css`, and `api_bridge.js` live directly in the **root folder** with relative links so GitHub Pages opens `index.html` cleanly right away:
1. Upload all files inside this folder to your GitHub repository root.
2. Go to **Settings → Pages → Build and deployment → Deploy from a branch (`main` / `/ (root)`)**.
3. Open your GitHub Pages URL (`https://<username>.github.io/<repo>/`) — `index.html` opens immediately and all 3 portals (including Admin login, Volunteer login, IVR, 4-digit PIN, 1-min unaccepted Admin alert, and `.xlsx`/`.csv` upload) work right inside the browser!

## 2. Run Locally with Python for Multi-Laptop Sync & Live Gmail SMTP
GitHub Pages only hosts static HTML/JS (it cannot execute Python `smtplib` or sync across separate laptops). For live multi-laptop hotspot demos and real Gmail delivery:
1. Extract this folder on **Laptop 1 ONLY** and run `start_windows.bat` (or `python app.py`).
2. `api_bridge.js` automatically detects `app.py` and switches to the live Python backend (`data.json` + Gmail SMTP).
3. Open on the same mobile hotspot:
   - **Admin:** `http://localhost:5000/admin` (`Admin123` / `Admin@123`)
   - **Volunteer:** `http://<Laptop1-IP>:5000/volunteer` (e.g. `VOL-101` / `PG101`)
   - **User / External QR:** `http://<Laptop1-IP>:5000/user`

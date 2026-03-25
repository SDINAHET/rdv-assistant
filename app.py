from flask import Flask, request, render_template, send_file, redirect, url_for
import easyocr
import cv2
import numpy as np
from PIL import Image
import os
from datetime import datetime, timedelta, timezone
from ics import Calendar, Event
import uuid
import re

app = Flask(__name__)

UPLOAD_FOLDER = "uploads"
OUTPUT_FILE = "output/calendar.ics"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs("output", exist_ok=True)

# 🔥 OCR IA
reader = easyocr.Reader(['fr', 'en'], gpu=False)

# =========================
# LOAD IMAGE / PDF / GIF
# =========================
def load_images(path):
    images = []

    if path.lower().endswith(".pdf"):
        from pdf2image import convert_from_path
        images = convert_from_path(path)

    elif path.lower().endswith(".gif"):
        img = Image.open(path)
        while True:
            images.append(img.copy().convert("RGB"))
            try:
                img.seek(len(images))
            except:
                break

    else:
        img = Image.open(path)
        images.append(img.convert("RGB"))

    return images


# =========================
# PREPROCESS
# =========================
def preprocess(pil_img):
    img = np.array(pil_img)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    gray = cv2.equalizeHist(gray)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)

    return gray


# =========================
# OCR GLOBAL (FIABLE)
# =========================
def extract_text(path):
    text = ""

    for pil_img in load_images(path):
        img = preprocess(pil_img)

        results = reader.readtext(img, detail=0)
        text += " ".join(results) + " "

    print("\n=== OCR TEXT ===\n", text)

    return text.lower()


# =========================
# NORMALISATION OCR
# =========================
def normalize(text):

    # corrections OCR fréquentes
    text = text.replace("o", "0")
    text = text.replace("l", "1")

    text = text.replace("2o26", "2026")
    text = text.replace("3o", "30")
    text = text.replace("l2", "12")
    text = text.replace("l5", "15")

    text = text.replace(".", ":")
    text = text.replace("h", ":")

    return text


# =========================
# 🔥 EXTRACTION RDV (ROBUSTE)
# =========================
def extract_events(text):

    events = []
    text = normalize(text)

    print("\n=== CLEAN TEXT ===\n", text)

    # 🔥 toutes les dates possibles
    date_matches = re.findall(r"\d{2}[- ]\d{2}[- ]\d{2,4}", text)

    print("\nDATES DETECTED:", date_matches)

    for d in date_matches:

        # corriger format
        d_fixed = d.replace(" ", "-")
        parts = d_fixed.split("-")

        if len(parts[2]) == 2:
            parts[2] = "20" + parts[2]

        try:
            date_obj = datetime.strptime("-".join(parts), "%d-%m-%Y")
        except:
            continue

        # récupérer bloc autour
        idx = text.find(d)
        block = text[idx: idx + 120]

        # heure flexible
        time_match = re.search(r"(\d{1,2})[: ](\d{2})", block)

        if not time_match:
            continue

        hour = int(time_match.group(1))
        minute = int(time_match.group(2))

        if hour > 23:
            hour = hour // 10
        if minute > 59:
            minute = minute // 10

        start = date_obj.replace(hour=hour, minute=minute)

        # 🔥 détection métier
        if "bilan" in block:
            title = "Bilan"
            duration = 45

        elif "contact" in block:
            title = "Contact de suivi"
            duration = 15

        elif "validation" in block:
            title = "Entretien de validation"
            duration = 45

        elif "marketing" in block:
            title = "Marketing de soi"
            duration = 60

        elif "territoire" in block:
            title = "Mon territoire et moi"
            duration = 90

        elif "diagnostic" in block:
            title = "Entretien de Diagnostic"
            duration = 60

        else:
            continue

        end = start + timedelta(minutes=duration)

        events.append((title, start, end))

    print("\n=== EVENTS ===")
    for e in events:
        print(e)

    return events


# =========================
# ICS GOOGLE
# =========================
def generate_ics(events):
    cal = Calendar()

    for title, start, end in events:
        e = Event()
        e.name = title
        e.begin = start.replace(tzinfo=timezone.utc)
        e.end = end.replace(tzinfo=timezone.utc)

        e.uid = str(uuid.uuid4())
        e.created = datetime.now(timezone.utc)

        cal.events.add(e)

    with open(OUTPUT_FILE, "w") as f:
        f.writelines(cal)


# =========================
# ROUTES
# =========================
@app.route("/", methods=["GET", "POST"])
def index():

    if request.method == "POST":

        file = request.files.get("file")

        if not file or file.filename == "":
            return "❌ Aucun fichier"

        path = os.path.join(UPLOAD_FOLDER, file.filename)
        file.save(path)

        text = extract_text(path)
        events = extract_events(text)

        if not events:
            return "❌ Aucun RDV détecté (OCR corrigé)"

        generate_ics(events)

        return render_template("index.html", success=True, events=events)

    return render_template("index.html", success=False)


@app.route("/reset")
def reset():

    if os.path.exists(OUTPUT_FILE):
        os.remove(OUTPUT_FILE)

    for f in os.listdir(UPLOAD_FOLDER):
        os.remove(os.path.join(UPLOAD_FOLDER, f))

    return redirect(url_for("index"))


@app.route("/download")
def download():

    if not os.path.exists(OUTPUT_FILE):
        return "❌ Aucun ICS"

    return send_file(
        OUTPUT_FILE,
        as_attachment=True,
        download_name="rdv.ics",
        mimetype="text/calendar"
    )


# =========================
# RUN
# =========================
if __name__ == "__main__":
    app.run(debug=True)

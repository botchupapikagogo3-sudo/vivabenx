from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
from werkzeug.utils import secure_filename
from bson import ObjectId
from pymongo import MongoClient
from datetime import datetime
import os, uuid, smtplib
from email.message import EmailMessage
from dotenv import load_dotenv

# ------------ Load .env (optional) -------------
load_dotenv()

# ------------ Config -------------
MONGO_URI = os.getenv("MONGO_URI", "mongodb+srv://vivabenx:vivabenx@cluster0.vd7qvzv.mongodb.net/?retryWrites=true&w=majority&appName=Cluster0")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret")

SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
SMTP_FROM = os.getenv("SMTP_FROM", SMTP_USER or "no-reply@example.com")
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() in ("1", "true", "yes")

UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", os.path.join(os.path.dirname(__file__), "uploads"))
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# Mongo
client = MongoClient(MONGO_URI)
db = client["vivabenx"]
areas_col = db["areas"]
reservations_col = db["reservations"]
inspections_col = db["inspections"]  # checklists (check-in e check-out)

# ------------ Helpers -------------
def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def save_photos(files):
    saved = []
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    for f in files:
        if not f or f.filename == "":
            continue
        if allowed_file(f.filename):
            ext = f.filename.rsplit(".", 1)[1].lower()
            name = f"{uuid.uuid4().hex}.{ext}"
            path = os.path.join(app.config["UPLOAD_FOLDER"], secure_filename(name))
            f.save(path)
            saved.append(name)
    return saved

def send_email(to_email, subject, body):
    if not SMTP_HOST or not SMTP_FROM:
        return False, "SMTP não configurado. Defina SMTP_HOST/SMTP_PORT/SMTP_USER/SMTP_PASS/SMTP_FROM."
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = SMTP_FROM
    msg["To"] = to_email
    msg.set_content(body)

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            if SMTP_USE_TLS:
                server.starttls()
            if SMTP_USER:
                server.login(SMTP_USER, SMTP_PASS)
            server.send_message(msg)
        return True, "E-mail enviado com sucesso."
    except Exception as e:
        return False, f"Falha ao enviar e-mail: {e}"

def oid(x):
    return ObjectId(str(x))

# ------------ Routes -------------
@app.route("/")
def index():
    areas_count = areas_col.count_documents({})
    reservations_count = reservations_col.count_documents({})
    inspections_count = inspections_col.count_documents({})
    recent_reservations = list(reservations_col.find({}).sort("created_at", -1).limit(5))
    # map area names
    names = {str(a["_id"]): a["name"] for a in areas_col.find({}, {"name": 1})}
    for r in recent_reservations:
        r["area_name"] = names.get(str(r["area_id"]), "Área")
    return render_template("index.html",
                           areas_count=areas_count,
                           reservations_count=reservations_count,
                           inspections_count=inspections_count,
                           recent_reservations=recent_reservations)

# ---- Areas ----
@app.route("/areas", methods=["GET", "POST"])
def areas():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        checklist_csv = request.form.get("checklist_items", "").strip()
        checklist_items = [i.strip() for i in checklist_csv.split(",") if i.strip()] if checklist_csv else []
        if not name:
            flash("Nome da área é obrigatório.", "error")
            return redirect(url_for("areas"))
        areas_col.insert_one({
            "name": name,
            "description": description,
            "checklist_items": checklist_items,
            "created_at": datetime.utcnow()
        })
        flash("Área cadastrada com sucesso!", "success")
        return redirect(url_for("areas"))

    all_areas = list(areas_col.find({}).sort("created_at", -1))
    return render_template("areas_list.html", areas=all_areas)

@app.route("/areas/<area_id>")
def area_detail(area_id):
    area = areas_col.find_one({"_id": oid(area_id)})
    if not area:
        flash("Área não encontrada.", "error")
        return redirect(url_for("areas"))
    area_reservations = list(reservations_col.find({"area_id": area["_id"]}).sort("created_at", -1))
    return render_template("area_detail.html", area=area, area_reservations=area_reservations)

@app.route("/areas/<area_id>/add-item", methods=["POST"])
def area_add_item(area_id):
    item = request.form.get("item", "").strip()
    if not item:
        flash("Informe o item.", "error")
        return redirect(url_for("area_detail", area_id=area_id))
    areas_col.update_one({"_id": oid(area_id)}, {"$push": {"checklist_items": item}})
    flash("Item adicionado ao check-list da área.", "success")
    return redirect(url_for("area_detail", area_id=area_id))

@app.route("/areas/<area_id>/delete", methods=["POST"])
def area_delete(area_id):
    areas_col.delete_one({"_id": oid(area_id)})
    flash("Área removida.", "success")
    return redirect(url_for("areas"))

# ---- Reservations ----
@app.route("/reservations", methods=["GET", "POST"])
def reservations():
    if request.method == "POST":
        area_id = request.form.get("area_id")
        user_name = request.form.get("user_name", "").strip()
        user_email = request.form.get("user_email", "").strip()
        start_dt = request.form.get("start_dt")
        end_dt = request.form.get("end_dt")
        if not (area_id and user_name and user_email and start_dt and end_dt):
            flash("Preencha todos os campos de reserva.", "error")
            return redirect(url_for("reservations"))

        try:
            start = datetime.fromisoformat(start_dt)
            end = datetime.fromisoformat(end_dt)
        except Exception:
            flash("Datas inválidas. Use o seletor de data/hora.", "error")
            return redirect(url_for("reservations"))

        area = areas_col.find_one({"_id": oid(area_id)})
        if not area:
            flash("Área inválida.", "error")
            return redirect(url_for("reservations"))

        reservations_col.insert_one({
            "area_id": area["_id"],
            "user_name": user_name,
            "user_email": user_email,
            "start_dt": start,
            "end_dt": end,
            "status": "pendente",
            "created_at": datetime.utcnow()
        })
        flash("Reserva registrada!", "success")
        return redirect(url_for("reservations"))

    all_areas = list(areas_col.find({}, {"name": 1}))
    all_reservations = list(reservations_col.find({}).sort("created_at", -1))
    names = {str(a["_id"]): a["name"] for a in areas_col.find({}, {"name": 1})}
    for r in all_reservations:
        r["area_name"] = names.get(str(r["area_id"]), "Área")
    return render_template("reservations_list.html", areas=all_areas, reservations=all_reservations)

@app.route("/reservations/<res_id>")
def reservation_detail(res_id):
    res = reservations_col.find_one({"_id": oid(res_id)})
    if not res:
        flash("Reserva não encontrada.", "error")
        return redirect(url_for("reservations"))
    area = areas_col.find_one({"_id": res["area_id"]})
    checkins = list(inspections_col.find({"reservation_id": res["_id"], "type": "checkin"}).sort("created_at", -1))
    checkouts = list(inspections_col.find({"reservation_id": res["_id"], "type": "checkout"}).sort("created_at", -1))
    return render_template("reservation_detail.html", res=res, area=area, checkins=checkins, checkouts=checkouts)

@app.route("/reservations/<res_id>/checklist", methods=["POST"])
def submit_checklist(res_id):
    res = reservations_col.find_one({"_id": oid(res_id)})
    if not res:
        flash("Reserva não encontrada.", "error")
        return redirect(url_for("reservations"))
    area = areas_col.find_one({"_id": res["area_id"]})
    if not area:
        flash("Área inválida.", "error")
        return redirect(url_for("reservations"))

    insp_type = request.form.get("type", "checkin")
    general_notes = request.form.get("general_notes", "").strip()

    items_status = {}
    items_notes = {}
    for idx, item in enumerate(area.get("checklist_items", [])):
        status = request.form.get(f"status_{idx}", "regular")
        note = request.form.get(f"note_{idx}", "").strip()
        items_status[item] = status
        if note:
            items_notes[item] = note

    photos = save_photos(request.files.getlist("photos"))

    inspections_col.insert_one({
        "reservation_id": res["_id"],
        "area_id": area["_id"],
        "type": insp_type,  # checkin | checkout
        "items_status": items_status,
        "items_notes": items_notes,
        "general_notes": general_notes,
        "photos": photos,
        "created_at": datetime.utcnow()
    })
    flash("Check-list registrado com sucesso!", "success")
    return redirect(url_for("reservation_detail", res_id=res_id))

@app.route("/reservations/<res_id>/send-email", methods=["POST"])
def send_reservation_email(res_id):
    res = reservations_col.find_one({"_id": oid(res_id)})
    if not res:
        flash("Reserva não encontrada.", "error")
        return redirect(url_for("reservations"))
    area = areas_col.find_one({"_id": res["area_id"]})

    # resumo simples
    subject = f"Informações da sua reserva - {area.get('name', 'Área')}"
    lines = [
        f"Olá, {res.get('user_name')}!",
        "",
        f"Reserva da área: {area.get('name')}",
        f"Início: {res.get('start_dt')}",
        f"Término: {res.get('end_dt')}",
        f"Status: {res.get('status', 'pendente')}",
        "",
        "Qualquer dúvida, responda este e-mail."
    ]
    ok, msg = send_email(res.get("user_email", ""), subject, "\n".join(lines))
    flash(msg, "success" if ok else "error")
    return redirect(url_for("reservation_detail", res_id=res_id))

# ---- Uploads ----
@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

if __name__ == "__main__":
    # For dev only
    app.run(host="0.0.0.0", port=5010, debug=True)

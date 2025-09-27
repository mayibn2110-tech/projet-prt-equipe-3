from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
import sqlite3, os
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
from functools import wraps

DB_NAME = "database.db"
UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"pdf","doc","docx","ppt","pptx","xls","xlsx","txt"}

app = Flask(__name__)
app.config["SECRET_KEY"] = "change-me"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def current_user():
    return session.get("user")

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not current_user():
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper

def prof_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        u = current_user()
        if not u or u.get("role") != "prof":
            flash("Accès réservé au professeur.","error")
            return redirect(url_for("index"))
        return f(*args, **kwargs)
    return wrapper

@app.route("/")
def index():
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT * FROM annonces ORDER BY id DESC LIMIT 5")
    annonces=cur.fetchall()
    conn.close()
    return render_template("index.html", annonces=annonces, user=current_user())

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method=="POST":
        nom=request.form["nom"].strip()
        email=request.form["email"].lower().strip()
        pwd=request.form["password"]
        role=request.form.get("role","etudiant")
        if role not in ("etudiant","prof"): role="etudiant"
        if not nom or not email or not pwd:
            flash("Tous les champs sont obligatoires.","error")
            return render_template("register.html")
        conn=get_db(); cur=conn.cursor()
        try:
            cur.execute("INSERT INTO membres (nom,email,password_hash,role) VALUES (?,?,?,?)",
                        (nom,email,generate_password_hash(pwd),role))
            conn.commit(); conn.close()
            flash("Inscription réussie ✅","success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            conn.close(); flash("Cet email existe déjà.","error")
    return render_template("register.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        email=request.form["email"].lower().strip()
        pwd=request.form["password"]
        conn=get_db(); cur=conn.cursor()
        cur.execute("SELECT * FROM membres WHERE email=?",(email,))
        u=cur.fetchone(); conn.close()
        if u and check_password_hash(u["password_hash"],pwd):
            session["user"] = dict(u)
            return redirect(url_for("index"))
        flash("Email ou mot de passe incorrect.","error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("index"))

@app.route("/annonces")
def annonces():
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT a.*, m.nom AS auteur_nom FROM annonces a JOIN membres m ON m.id=a.auteur_id ORDER BY a.id DESC")
    data=cur.fetchall(); conn.close()
    return render_template("annonces.html", annonces=data, user=current_user())

@app.route("/ajouter_annonce", methods=["GET","POST"])
@login_required
def ajouter_annonce():
    if request.method=="POST":
        titre=request.form["titre"].strip()
        contenu=request.form["contenu"].strip()
        f=request.files.get("fichier"); filename=None
        if f and f.filename:
            ext=f.filename.rsplit(".",1)[-1].lower()
            if ext in ALLOWED_EXTENSIONS:
                safe=secure_filename(f.filename)
                path=os.path.join(UPLOAD_FOLDER,safe)
                base,e=os.path.splitext(safe); i=1
                while os.path.exists(path):
                    safe=f"{base}_{i}{e}"; path=os.path.join(UPLOAD_FOLDER,safe); i+=1
                f.save(path); filename=safe
            else:
                flash("Type de fichier non autorisé.","error")
                return render_template("ajouter_annonce.html", user=current_user())
        if not titre or not contenu:
            flash("Titre et contenu obligatoires.","error")
            return render_template("ajouter_annonce.html", user=current_user())
        conn=get_db(); cur=conn.cursor()
        cur.execute("INSERT INTO annonces (titre,contenu,fichier,auteur_id,date_creation) VALUES (?,?,?,?,?)",
                    (titre,contenu,filename,current_user()['id'],datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit(); conn.close()
        flash("Annonce publiée ✅","success")
        return redirect(url_for("annonces"))
    return render_template("ajouter_annonce.html", user=current_user())

@app.route("/uploads/<path:fname>")
def download_file(fname):
    return send_from_directory(UPLOAD_FOLDER, fname, as_attachment=True)

@app.route("/admin")
@prof_required
def admin():
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT id,nom,email,role FROM membres ORDER BY id")
    membres=cur.fetchall()
    cur.execute("SELECT a.id,a.titre,a.fichier,a.date_creation,m.nom AS auteur_nom FROM annonces a JOIN membres m ON m.id=a.auteur_id ORDER BY a.id DESC")
    annonces=cur.fetchall()
    conn.close()
    return render_template("admin.html", membres=membres, annonces=annonces, user=current_user())

@app.route("/admin/delete_membre/<int:mid>")
@prof_required
def delete_membre(mid):
    conn=get_db(); cur=conn.cursor()
    cur.execute("DELETE FROM membres WHERE id=?", (mid,))
    conn.commit(); conn.close()
    flash("Membre supprimé.","success")
    return redirect(url_for("admin"))

@app.route("/admin/delete_annonce/<int:aid>")
@prof_required
def delete_annonce(aid):
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT fichier FROM annonces WHERE id=?",(aid,))
    row=cur.fetchone()
    if row and row["fichier"]:
        try: os.remove(os.path.join(UPLOAD_FOLDER,row["fichier"]))
        except FileNotFoundError: pass
    cur.execute("DELETE FROM annonces WHERE id=?", (aid,))
    conn.commit(); conn.close()
    flash("Annonce supprimée.","success")
    return redirect(url_for("admin"))

if __name__=="__main__":
    app.run(host="0.0.0.0", port=5000)

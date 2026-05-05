from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
import sqlite3
import json
from datetime import datetime

app = FastAPI(title="Post Coursier API V9")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def init_db():
    conn = sqlite3.connect('coursiers.db')
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS coursiers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nom TEXT NOT NULL,
            prenoms TEXT NOT NULL,
            photo_piece TEXT,
            photo_moto TEXT NOT NULL,
            selfie TEXT NOT NULL,
            tel1 TEXT NOT NULL,
            tel2 TEXT,
            whatsapp TEXT NOT NULL,
            boutique TEXT,
            id_plateforme TEXT,
            residence TEXT NOT NULL,
            tarif_base INTEGER NOT NULL,
            is_express INTEGER DEFAULT 0,
            express_paid INTEGER DEFAULT 0,
            disponible INTEGER DEFAULT 0,
            verified INTEGER DEFAULT 1,
            trust_score INTEGER DEFAULT 100,
            likes INTEGER DEFAULT 0,
            liked_by TEXT DEFAULT '[]',
            comments TEXT DEFAULT '[]',
            date_inscription TEXT,
            last_seen TEXT
        )
    ''')
    conn.commit()
    conn.close()

init_db()

class CoursierCreate(BaseModel):
    nom: str
    prenoms: str
    photo_piece: Optional[str] = None
    photo_moto: str
    selfie: str
    tel1: str
    tel2: Optional[str] = None
    whatsapp: str
    boutique: Optional[str] = None
    id_plateforme: Optional[str] = None
    residence: str
    tarif_base: int
    is_express: bool = False

class CoursierUpdate(BaseModel):
    disponible: Optional[bool] = None
    express_paid: Optional[bool] = None

class CommentCreate(BaseModel):
    author: str
    text: str
    rating: int

class LikeRequest(BaseModel):
    user_id: str

def dict_factory(cursor, row):
    d = {}
    for idx, col in enumerate(cursor.description):
        d[col[0]] = row[idx]
    return d

def get_coursier_dict(row):
    if not row: return None
    row['liked_by'] = json.loads(row['liked_by'])
    row['comments'] = json.loads(row['comments'])
    row['is_express'] = bool(row['is_express'])
    row['express_paid'] = bool(row['express_paid'])
    row['disponible'] = bool(row['disponible'])
    row['verified'] = bool(row['verified'])
    return row

@app.get("/")
def root():
    return {"message": "Post Coursier API V9 - Live", "docs": "/docs"}

@app.post("/coursiers", status_code=201)
def create_coursier(coursier: CoursierCreate):
    conn = sqlite3.connect('coursiers.db')
    conn.row_factory = dict_factory
    c = conn.cursor()
    now = datetime.now().isoformat()
    c.execute('''
        INSERT INTO coursiers (nom, prenoms, photo_piece, photo_moto, selfie, tel1, tel2, whatsapp,
        boutique, id_plateforme, residence, tarif_base, is_express, date_inscription, last_seen)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    ''', (coursier.nom, coursier.prenoms, coursier.photo_piece, coursier.photo_moto, coursier.selfie,
          coursier.tel1, coursier.tel2, coursier.whatsapp, coursier.boutique, coursier.id_plateforme,
          coursier.residence, coursier.tarif_base, int(coursier.is_express), now, now))
    conn.commit()
    coursier_id = c.lastrowid
    conn.close()
    return {"id": coursier_id, "message": "Coursier créé"}

@app.get("/coursiers")
def list_coursiers(disponible: Optional[bool] = None, commune: Optional[str] = None, limit: int = 20):
    conn = sqlite3.connect('coursiers.db')
    conn.row_factory = dict_factory
    c = conn.cursor()
    query = "SELECT * FROM coursiers WHERE 1=1"
    params = []
    if disponible is not None:
        query += " AND disponible =?"
        params.append(int(disponible))
    if commune:
        query += " AND residence LIKE?"
        params.append(f"%{commune}%")
    query += " ORDER BY (is_express * express_paid) DESC, disponible DESC, trust_score DESC LIMIT?"
    params.append(limit)
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    return [get_coursier_dict(row) for row in rows]

@app.get("/coursiers/{coursier_id}")
def get_coursier(coursier_id: int):
    conn = sqlite3.connect('coursiers.db')
    conn.row_factory = dict_factory
    c = conn.cursor()
    c.execute("SELECT * FROM coursiers WHERE id =?", (coursier_id,))
    row = c.fetchone()
    conn.close()
    if not row: raise HTTPException(404, "Coursier introuvable")
    return get_coursier_dict(row)

@app.patch("/coursiers/{coursier_id}")
def update_coursier(coursier_id: int, update: CoursierUpdate):
    conn = sqlite3.connect('coursiers.db')
    c = conn.cursor()
    if update.disponible is not None:
        c.execute("UPDATE coursiers SET disponible =?, last_seen =? WHERE id =?",
                  (int(update.disponible), datetime.now().isoformat(), coursier_id))
    if update.express_paid is not None:
        c.execute("UPDATE coursiers SET express_paid =? WHERE id =?",
                  (int(update.express_paid), coursier_id))
    conn.commit()
    conn.close()
    return {"message": "Mis à jour"}

@app.post("/coursiers/{coursier_id}/like")
def toggle_like(coursier_id: int, req: LikeRequest):
    conn = sqlite3.connect('coursiers.db')
    conn.row_factory = dict_factory
    c = conn.cursor()
    c.execute("SELECT liked_by, likes FROM coursiers WHERE id =?", (coursier_id,))
    row = c.fetchone()
    if not row: raise HTTPException(404, "Coursier introuvable")
    liked_by = json.loads(row['liked_by'])
    likes = row['likes']
    if req.user_id in liked_by:
        liked_by.remove(req.user_id)
        likes -= 1
        action = "unliked"
    else:
        liked_by.append(req.user_id)
        likes += 1
        action = "liked"
    c.execute("UPDATE coursiers SET liked_by =?, likes =? WHERE id =?",
              (json.dumps(liked_by), likes, coursier_id))
    conn.commit()
    conn.close()
    return {"action": action, "likes": likes}

@app.post("/coursiers/{coursier_id}/comments", status_code=201)
def add_comment(coursier_id: int, comment: CommentCreate):
    if comment.rating < 1 or comment.rating > 5:
        raise HTTPException(400, "Note entre 1 et 5")
    conn = sqlite3.connect('coursiers.db')
    conn.row_factory = dict_factory
    c = conn.cursor()
    c.execute("SELECT comments FROM coursiers WHERE id =?", (coursier_id,))
    row = c.fetchone()
    if not row: raise HTTPException(404, "Coursier introuvable")
    comments = json.loads(row['comments'])
    new_comment = {
        "author": comment.author,
        "text": comment.text,
        "rating": comment.rating,
        "date": datetime.now().strftime("%d/%m/%Y %H:%M")
    }
    comments.append(new_comment)
    avg_rating = sum(com['rating'] for com in comments) / len(comments)
    trust_score = min(100, int(70 + avg_rating * 6))
    c.execute("UPDATE coursiers SET comments =?, trust_score =? WHERE id =?",
              (json.dumps(comments), trust_score, coursier_id))
    conn.commit()
    conn.close()
    return {"message": "Avis ajouté", "trust_score": trust_score}

@app.delete("/coursiers/{coursier_id}")
def delete_coursier(coursier_id: int):
    conn = sqlite3.connect('coursiers.db')
    c = conn.cursor()
    c.execute("DELETE FROM coursiers WHERE id =?", (coursier_id,))
    conn.commit()
    conn.close()
    return {"message": "Coursier supprimé"}

@app.get("/stats")
def get_stats():
    conn = sqlite3.connect('coursiers.db')
    c = conn.cursor()
    total = c.execute("SELECT COUNT(*) FROM coursiers").fetchone()[0]
    dispo = c.execute("SELECT COUNT(*) FROM coursiers WHERE disponible = 1").fetchone()[0]
    today = datetime.now().strftime("%Y-%m-%d")
    today_count = c.execute("SELECT COUNT(*) FROM coursiers WHERE date_inscription LIKE?", (f"{today}%",)).fetchone()[0]
    conn.close()
    return {"total": total, "disponibles": dispo, "inscrits_aujourdhui": today_count}
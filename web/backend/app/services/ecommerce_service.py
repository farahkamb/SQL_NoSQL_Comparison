"""Service CRUD e-commerce reel sur MySQL, MongoDB references et MongoDB embedded."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from bson.decimal128 import Decimal128
from pymongo.errors import DuplicateKeyError

from app.services.db_manager import (
    get_mongo_client,
    get_mysql_connection,
    resolve_dataset,
    serialize_value,
)

CLIENT_STATUSES = ("ACTIF", "INACTIF")
ORDER_STATUSES = ("EN_ATTENTE", "PAYEE", "EXPEDIEE", "LIVREE", "ANNULEE")
PAYMENT_MODES = ("CARTE", "VIREMENT", "ESPECES", "WALLET")
PAYMENT_STATUSES = ("ACCEPTE", "REFUSE", "REMBOURSE")


class EntityNotFoundError(Exception):
    pass


class EntityConflictError(Exception):
    pass


def _to_decimal2(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _to_d128(value: Any) -> Decimal128:
    return Decimal128(_to_decimal2(value))


def _parse_date_to_dt(raw: str | None) -> datetime:
    if not raw:
        now = datetime.now()
        return datetime(now.year, now.month, now.day)
    try:
        parsed = date.fromisoformat(raw[:10])
        return datetime(parsed.year, parsed.month, parsed.day)
    except ValueError as exc:
        raise ValueError("Format de date invalide (attendu : YYYY-MM-DD).") from exc


def _next_mongo_id(col) -> int:
    doc = col.find_one(sort=[("_id", -1)], projection={"_id": 1})
    return int(doc["_id"]) + 1 if doc else 1


def _validate_model(model: str) -> str:
    key = (model or "").strip().lower()
    if key not in ("mysql", "references", "embedded"):
        raise ValueError("Modele invalide. Valeurs autorisees : mysql, references, embedded.")
    return key


def _target_db_name(model: str, dataset: str) -> str:
    ds = resolve_dataset(dataset)
    if model == "mysql":
        return str(ds["mysql_db"])
    if model == "references":
        return str(ds["references_db"])
    return str(ds["embedded_db"])


# ============================================================
# CATEGORIES
# ============================================================

def list_categories(model: str, dataset: str = "10k") -> list[dict[str, Any]]:
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=True)
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT id_categorie, libelle FROM categories ORDER BY libelle ASC")
            return [serialize_value(r) for r in cur.fetchall()]
        finally:
            cur.close()
            conn.close()

    db = get_mongo_client()[db_name]
    docs = list(db.categories.find({}, {"libelle": 1}).sort("libelle", 1))
    return [{"id_categorie": d["_id"], "libelle": d["libelle"]} for d in docs]


# ============================================================
# CLIENTS CRUD
# ============================================================

def list_clients(
    model: str,
    dataset: str = "10k",
    search: str | None = None,
    statut: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)
    page = max(1, page)
    page_size = max(1, min(page_size, 100))
    offset = (page - 1) * page_size
    search_clean = (search or "").strip()

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=True)
        cur = conn.cursor(dictionary=True)
        try:
            where: list[str] = []
            params: list[Any] = []
            if search_clean:
                like = f"%{search_clean}%"
                where.append("(nom LIKE %s OR email LIKE %s OR ville LIKE %s)")
                params.extend([like, like, like])
            if statut and statut in CLIENT_STATUSES:
                where.append("statut = %s")
                params.append(statut)
            where_sql = f"WHERE {' AND '.join(where)}" if where else ""
            cur.execute(f"SELECT COUNT(*) AS total FROM clients {where_sql}", tuple(params))
            total = int(cur.fetchone()["total"])
            cur.execute(
                f"""
                SELECT id_client, nom, email, ville, region, date_inscription, statut
                FROM clients {where_sql}
                ORDER BY id_client DESC
                LIMIT %s OFFSET %s
                """,
                tuple(params + [page_size, offset]),
            )
            items = [serialize_value(r) for r in cur.fetchall()]
            return {"model": m, "database": db_name, "total": total, "page": page, "page_size": page_size, "items": items}
        finally:
            cur.close()
            conn.close()

    db = get_mongo_client()[db_name]
    flt: dict[str, Any] = {}
    if search_clean:
        rx = {"$regex": re.escape(search_clean), "$options": "i"}
        flt["$or"] = [{"nom": rx}, {"email": rx}, {"ville": rx}]
    if statut and statut in CLIENT_STATUSES:
        flt["statut"] = statut

    total = int(db.clients.count_documents(flt))
    docs = list(
        db.clients.find(flt)
        .sort("_id", -1)
        .skip(offset)
        .limit(page_size)
    )
    items = [
        {
            "id_client": d["_id"],
            "nom": d.get("nom"),
            "email": d.get("email"),
            "ville": d.get("ville"),
            "region": d.get("region"),
            "date_inscription": serialize_value(d.get("date_inscription")),
            "statut": d.get("statut"),
        }
        for d in docs
    ]
    return {"model": m, "database": db_name, "total": total, "page": page, "page_size": page_size, "items": items}


def get_client_detail(model: str, client_id: int, dataset: str = "10k") -> dict[str, Any]:
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=True)
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(
                "SELECT id_client, nom, email, ville, region, date_inscription, statut FROM clients WHERE id_client = %s",
                (client_id,),
            )
            row = cur.fetchone()
            if not row:
                raise EntityNotFoundError(f"Client #{client_id} introuvable dans MySQL ({db_name}).")
            cur.execute(
                """
                SELECT COUNT(*) AS order_count, COALESCE(SUM(montant_total), 0) AS total_spent
                FROM commandes WHERE id_client = %s
                """,
                (client_id,),
            )
            stats = cur.fetchone()
            cur.execute(
                """
                SELECT id_commande, date_commande, statut, montant_total, ville_livraison
                FROM commandes WHERE id_client = %s
                ORDER BY date_commande DESC LIMIT 10
                """,
                (client_id,),
            )
            recent = [serialize_value(r) for r in cur.fetchall()]
            out = serialize_value(row)
            out["order_count"] = int(stats["order_count"])
            out["total_spent"] = float(stats["total_spent"] or 0)
            out["recent_orders"] = recent
            return out
        finally:
            cur.close()
            conn.close()

    db = get_mongo_client()[db_name]
    doc = db.clients.find_one({"_id": client_id})
    if not doc:
        raise EntityNotFoundError(f"Client #{client_id} introuvable dans MongoDB {m} ({db_name}).")

    client_field = "id_client" if m == "references" else "client.id_client"
    agg = list(
        db.commandes.aggregate([
            {"$match": {client_field: client_id}},
            {"$group": {"_id": None, "order_count": {"$sum": 1}, "total_spent": {"$sum": "$montant_total"}}},
        ])
    )
    order_count = int(agg[0]["order_count"]) if agg else 0
    total_spent = serialize_value(agg[0]["total_spent"]) if agg else 0.0
    recent_docs = list(
        db.commandes.find(
            {client_field: client_id},
            {"date_commande": 1, "statut": 1, "montant_total": 1, "ville_livraison": 1},
        )
        .sort("date_commande", -1)
        .limit(10)
    )
    return {
        "id_client": doc["_id"],
        "nom": doc.get("nom"),
        "email": doc.get("email"),
        "ville": doc.get("ville"),
        "region": doc.get("region"),
        "date_inscription": serialize_value(doc.get("date_inscription")),
        "statut": doc.get("statut"),
        "order_count": order_count,
        "total_spent": float(total_spent or 0),
        "recent_orders": [
            {
                "id_commande": r["_id"],
                "date_commande": serialize_value(r.get("date_commande")),
                "statut": r.get("statut"),
                "montant_total": serialize_value(r.get("montant_total")),
                "ville_livraison": r.get("ville_livraison"),
            }
            for r in recent_docs
        ],
    }


def create_client(model: str, payload: dict[str, Any], dataset: str = "10k") -> dict[str, Any]:
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)
    nom = str(payload["nom"]).strip()
    email = str(payload["email"]).strip().lower()
    ville = str(payload["ville"]).strip()
    region = str(payload["region"]).strip()
    statut = str(payload.get("statut", "ACTIF")).upper()
    if statut not in CLIENT_STATUSES:
        raise ValueError("Statut client invalide (ACTIF ou INACTIF).")
    date_dt = _parse_date_to_dt(payload.get("date_inscription"))

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=False)
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(
                """
                INSERT INTO clients (nom, email, ville, region, date_inscription, statut)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (nom, email, ville, region, date_dt.date(), statut),
            )
            new_id = int(cur.lastrowid)
            conn.commit()
            return get_client_detail(m, new_id, dataset)
        except Exception as exc:
            conn.rollback()
            if "Duplicate entry" in str(exc):
                raise EntityConflictError(f"Un client avec l'email '{email}' existe deja.") from exc
            raise
        finally:
            cur.close()
            conn.close()

    db = get_mongo_client()[db_name]
    new_id = _next_mongo_id(db.clients)
    try:
        db.clients.insert_one({
            "_id": new_id,
            "nom": nom,
            "email": email,
            "ville": ville,
            "region": region,
            "date_inscription": date_dt,
            "statut": statut,
        })
    except DuplicateKeyError as exc:
        raise EntityConflictError(f"Un client avec l'email '{email}' existe deja.") from exc
    return get_client_detail(m, new_id, dataset)


def update_client(model: str, client_id: int, payload: dict[str, Any], dataset: str = "10k") -> dict[str, Any]:
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)
    updates: dict[str, Any] = {}
    for field in ("nom", "email", "ville", "region"):
        if field in payload and payload[field] is not None:
            val = str(payload[field]).strip()
            if not val:
                raise ValueError(f"Le champ '{field}' ne peut pas etre vide.")
            updates[field] = val.lower() if field == "email" else val
    if "statut" in payload and payload["statut"] is not None:
        st = str(payload["statut"]).upper()
        if st not in CLIENT_STATUSES:
            raise ValueError("Statut client invalide (ACTIF ou INACTIF).")
        updates["statut"] = st
    if not updates:
        raise ValueError("Aucun champ valide a mettre a jour.")

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=False)
        cur = conn.cursor()
        try:
            cur.execute("SELECT id_client FROM clients WHERE id_client = %s", (client_id,))
            if cur.fetchone() is None:
                raise EntityNotFoundError(f"Client #{client_id} introuvable.")
            set_sql = ", ".join(f"`{k}` = %s" for k in updates)
            cur.execute(f"UPDATE clients SET {set_sql} WHERE id_client = %s", tuple(list(updates.values()) + [client_id]))
            conn.commit()
            return get_client_detail(m, client_id, dataset)
        except EntityNotFoundError:
            conn.rollback()
            raise
        except Exception as exc:
            conn.rollback()
            if "Duplicate entry" in str(exc):
                raise EntityConflictError("Cet email est deja utilise par un autre client.") from exc
            raise
        finally:
            cur.close()
            conn.close()

    db = get_mongo_client()[db_name]
    if db.clients.find_one({"_id": client_id}, {"_id": 1}) is None:
        raise EntityNotFoundError(f"Client #{client_id} introuvable.")
    try:
        db.clients.update_one({"_id": client_id}, {"$set": updates})
        # Maintient la coherence du sous-document client pour le modele imbrique si modifie
        if m == "embedded":
            emb_updates = {f"client.{k}": v for k, v in updates.items()}
            db.commandes.update_many({"client.id_client": client_id}, {"$set": emb_updates})
    except DuplicateKeyError as exc:
        raise EntityConflictError("Cet email est deja utilise par un autre client.") from exc
    return get_client_detail(m, client_id, dataset)


def delete_client(model: str, client_id: int, dataset: str = "10k") -> dict[str, Any]:
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=False)
        cur = conn.cursor()
        try:
            cur.execute("SELECT id_client FROM clients WHERE id_client = %s", (client_id,))
            if cur.fetchone() is None:
                raise EntityNotFoundError(f"Client #{client_id} introuvable.")
            cur.execute("SELECT COUNT(*) FROM commandes WHERE id_client = %s", (client_id,))
            n_orders = int(cur.fetchone()[0])
            if n_orders > 0:
                raise EntityConflictError(
                    f"Suppression refusee : le client #{client_id} possede {n_orders} commande(s) associee(s) (contrainte FK)."
                )
            cur.execute("DELETE FROM clients WHERE id_client = %s", (client_id,))
            conn.commit()
            return {"deleted": True, "id_client": client_id, "model": m, "database": db_name}
        except (EntityNotFoundError, EntityConflictError):
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    db = get_mongo_client()[db_name]
    if db.clients.find_one({"_id": client_id}, {"_id": 1}) is None:
        raise EntityNotFoundError(f"Client #{client_id} introuvable.")
    client_field = "id_client" if m == "references" else "client.id_client"
    n_orders = int(db.commandes.count_documents({client_field: client_id}))
    if n_orders > 0:
        raise EntityConflictError(
            f"Suppression refusee : le client #{client_id} possede {n_orders} commande(s) associee(s)."
        )
    db.clients.delete_one({"_id": client_id})
    return {"deleted": True, "id_client": client_id, "model": m, "database": db_name}


# ============================================================
# PRODUITS & STOCKS CRUD
# ============================================================

def list_products(
    model: str,
    dataset: str = "10k",
    search: str | None = None,
    id_categorie: int | None = None,
    low_stock_only: bool = False,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)
    page = max(1, page)
    page_size = max(1, min(page_size, 100))
    offset = (page - 1) * page_size
    search_clean = (search or "").strip()

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=True)
        cur = conn.cursor(dictionary=True)
        try:
            where: list[str] = []
            params: list[Any] = []
            if search_clean:
                where.append("p.nom LIKE %s")
                params.append(f"%{search_clean}%")
            if id_categorie is not None:
                where.append("p.id_categorie = %s")
                params.append(id_categorie)
            if low_stock_only:
                where.append("s.quantite <= s.seuil_alerte")
            where_sql = f"WHERE {' AND '.join(where)}" if where else ""
            cur.execute(
                f"""
                SELECT COUNT(*) AS total
                FROM produits p
                LEFT JOIN stocks s ON p.id_produit = s.id_produit
                {where_sql}
                """,
                tuple(params),
            )
            total = int(cur.fetchone()["total"])
            cur.execute(
                f"""
                SELECT p.id_produit, p.id_categorie, c.libelle AS categorie,
                       p.nom, p.prix, p.actif,
                       COALESCE(s.quantite, 0) AS quantite,
                       COALESCE(s.seuil_alerte, 10) AS seuil_alerte
                FROM produits p
                JOIN categories c ON p.id_categorie = c.id_categorie
                LEFT JOIN stocks s ON p.id_produit = s.id_produit
                {where_sql}
                ORDER BY p.id_produit DESC
                LIMIT %s OFFSET %s
                """,
                tuple(params + [page_size, offset]),
            )
            items = []
            for r in cur.fetchall():
                d = serialize_value(r)
                d["actif"] = bool(d["actif"])
                items.append(d)
            return {"model": m, "database": db_name, "total": total, "page": page, "page_size": page_size, "items": items}
        finally:
            cur.close()
            conn.close()

    db = get_mongo_client()[db_name]
    cat_map = {c["_id"]: c["libelle"] for c in db.categories.find({}, {"libelle": 1})}
    flt: dict[str, Any] = {}
    if search_clean:
        flt["nom"] = {"$regex": re.escape(search_clean), "$options": "i"}
    if id_categorie is not None:
        flt["id_categorie"] = id_categorie

    if m == "references":
        all_docs = list(db.produits.find(flt).sort("_id", -1))
        stock_map = {s["_id"]: s for s in db.stocks.find({})}
        items_all = []
        for d in all_docs:
            st = stock_map.get(d["_id"], {"quantite": 0, "seuil_alerte": 10})
            if low_stock_only and int(st.get("quantite", 0)) > int(st.get("seuil_alerte", 10)):
                continue
            items_all.append({
                "id_produit": d["_id"],
                "id_categorie": d.get("id_categorie"),
                "categorie": cat_map.get(d.get("id_categorie"), "Inconnue"),
                "nom": d.get("nom"),
                "prix": serialize_value(d.get("prix")),
                "actif": bool(d.get("actif", True)),
                "quantite": int(st.get("quantite", 0)),
                "seuil_alerte": int(st.get("seuil_alerte", 10)),
            })
        total = len(items_all)
        return {"model": m, "database": db_name, "total": total, "page": page, "page_size": page_size, "items": items_all[offset: offset + page_size]}

    # Embedded
    if low_stock_only:
        flt["stock"] = {"$type": "object"}
        flt["$expr"] = {"$lte": ["$stock.quantite", "$stock.seuil_alerte"]}
    total = int(db.produits.count_documents(flt))
    docs = list(db.produits.find(flt).sort("_id", -1).skip(offset).limit(page_size))
    items = []
    for d in docs:
        st = d.get("stock") or {"quantite": 0, "seuil_alerte": 10}
        items.append({
            "id_produit": d["_id"],
            "id_categorie": d.get("id_categorie"),
            "categorie": cat_map.get(d.get("id_categorie"), "Inconnue"),
            "nom": d.get("nom"),
            "prix": serialize_value(d.get("prix")),
            "actif": bool(d.get("actif", True)),
            "quantite": int(st.get("quantite", 0)),
            "seuil_alerte": int(st.get("seuil_alerte", 10)),
        })
    return {"model": m, "database": db_name, "total": total, "page": page, "page_size": page_size, "items": items}


def create_product(model: str, payload: dict[str, Any], dataset: str = "10k") -> dict[str, Any]:
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)
    nom = str(payload["nom"]).strip()
    id_categorie = int(payload["id_categorie"])
    prix = _to_decimal2(payload["prix"])
    if prix < 0:
        raise ValueError("Le prix doit etre positif ou nul.")
    actif = bool(payload.get("actif", True))
    quantite = int(payload.get("quantite", 0))
    seuil_alerte = int(payload.get("seuil_alerte", 10))
    if quantite < 0 or seuil_alerte < 0:
        raise ValueError("La quantite et le seuil d'alerte doivent etre >= 0.")

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=False)
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT libelle FROM categories WHERE id_categorie = %s", (id_categorie,))
            cat = cur.fetchone()
            if not cat:
                raise EntityNotFoundError(f"Categorie #{id_categorie} introuvable.")
            cur.execute(
                "INSERT INTO produits (id_categorie, nom, prix, actif) VALUES (%s, %s, %s, %s)",
                (id_categorie, nom, prix, actif),
            )
            new_id = int(cur.lastrowid)
            cur.execute(
                "INSERT INTO stocks (id_produit, quantite, seuil_alerte) VALUES (%s, %s, %s)",
                (new_id, quantite, seuil_alerte),
            )
            conn.commit()
            return {
                "id_produit": new_id,
                "id_categorie": id_categorie,
                "categorie": cat["libelle"],
                "nom": nom,
                "prix": float(prix),
                "actif": actif,
                "quantite": quantite,
                "seuil_alerte": seuil_alerte,
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    db = get_mongo_client()[db_name]
    cat = db.categories.find_one({"_id": id_categorie})
    if not cat:
        raise EntityNotFoundError(f"Categorie #{id_categorie} introuvable.")
    new_id = _next_mongo_id(db.produits)
    if m == "references":
        db.produits.insert_one({
            "_id": new_id,
            "id_categorie": id_categorie,
            "nom": nom,
            "prix": Decimal128(prix),
            "actif": actif,
        })
        db.stocks.insert_one({
            "_id": new_id,
            "quantite": quantite,
            "seuil_alerte": seuil_alerte,
        })
    else:
        db.produits.insert_one({
            "_id": new_id,
            "id_categorie": id_categorie,
            "nom": nom,
            "prix": Decimal128(prix),
            "actif": actif,
            "stock": {"quantite": quantite, "seuil_alerte": seuil_alerte},
        })
    return {
        "id_produit": new_id,
        "id_categorie": id_categorie,
        "categorie": cat["libelle"],
        "nom": nom,
        "prix": float(prix),
        "actif": actif,
        "quantite": quantite,
        "seuil_alerte": seuil_alerte,
    }


def update_product(model: str, product_id: int, payload: dict[str, Any], dataset: str = "10k") -> dict[str, Any]:
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)
    updates: dict[str, Any] = {}
    if "nom" in payload and payload["nom"] is not None:
        nom = str(payload["nom"]).strip()
        if not nom:
            raise ValueError("Le nom du produit ne peut pas etre vide.")
        updates["nom"] = nom
    if "id_categorie" in payload and payload["id_categorie"] is not None:
        updates["id_categorie"] = int(payload["id_categorie"])
    if "prix" in payload and payload["prix"] is not None:
        prix = _to_decimal2(payload["prix"])
        if prix < 0:
            raise ValueError("Le prix doit etre positif ou nul.")
        updates["prix"] = prix if m == "mysql" else Decimal128(prix)
    if "actif" in payload and payload["actif"] is not None:
        updates["actif"] = bool(payload["actif"])
    if not updates:
        raise ValueError("Aucun champ valide a mettre a jour.")

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=False)
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT id_produit FROM produits WHERE id_produit = %s", (product_id,))
            if not cur.fetchone():
                raise EntityNotFoundError(f"Produit #{product_id} introuvable.")
            if "id_categorie" in updates:
                cur.execute("SELECT id_categorie FROM categories WHERE id_categorie = %s", (updates["id_categorie"],))
                if not cur.fetchone():
                    raise EntityNotFoundError(f"Categorie #{updates['id_categorie']} introuvable.")
            set_sql = ", ".join(f"`{k}` = %s" for k in updates)
            cur.execute(f"UPDATE produits SET {set_sql} WHERE id_produit = %s", tuple(list(updates.values()) + [product_id]))
            conn.commit()
            cur.execute(
                """
                SELECT p.id_produit, p.id_categorie, c.libelle AS categorie, p.nom, p.prix, p.actif,
                       COALESCE(s.quantite, 0) AS quantite, COALESCE(s.seuil_alerte, 10) AS seuil_alerte
                FROM produits p
                JOIN categories c ON p.id_categorie = c.id_categorie
                LEFT JOIN stocks s ON p.id_produit = s.id_produit
                WHERE p.id_produit = %s
                """,
                (product_id,),
            )
            out = serialize_value(cur.fetchone())
            out["actif"] = bool(out["actif"])
            return out
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    db = get_mongo_client()[db_name]
    doc = db.produits.find_one({"_id": product_id})
    if not doc:
        raise EntityNotFoundError(f"Produit #{product_id} introuvable.")
    if "id_categorie" in updates and not db.categories.find_one({"_id": updates["id_categorie"]}):
        raise EntityNotFoundError(f"Categorie #{updates['id_categorie']} introuvable.")
    db.produits.update_one({"_id": product_id}, {"$set": updates})
    doc = db.produits.find_one({"_id": product_id})
    cat = db.categories.find_one({"_id": doc["id_categorie"]}) or {"libelle": "Inconnue"}
    st = (db.stocks.find_one({"_id": product_id}) if m == "references" else doc.get("stock")) or {"quantite": 0, "seuil_alerte": 10}
    return {
        "id_produit": doc["_id"],
        "id_categorie": doc["id_categorie"],
        "categorie": cat["libelle"],
        "nom": doc["nom"],
        "prix": serialize_value(doc["prix"]),
        "actif": bool(doc.get("actif", True)),
        "quantite": int(st.get("quantite", 0)),
        "seuil_alerte": int(st.get("seuil_alerte", 10)),
    }


def update_stock(model: str, product_id: int, quantite: int, seuil_alerte: int | None = None, dataset: str = "10k") -> dict[str, Any]:
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)
    if quantite < 0:
        raise ValueError("La quantite en stock doit etre >= 0.")
    if seuil_alerte is not None and seuil_alerte < 0:
        raise ValueError("Le seuil d'alerte doit etre >= 0.")

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=False)
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT id_produit FROM produits WHERE id_produit = %s", (product_id,))
            if not cur.fetchone():
                raise EntityNotFoundError(f"Produit #{product_id} introuvable.")
            if seuil_alerte is not None:
                cur.execute(
                    """
                    INSERT INTO stocks (id_produit, quantite, seuil_alerte)
                    VALUES (%s, %s, %s)
                    ON DUPLICATE KEY UPDATE quantite = VALUES(quantite), seuil_alerte = VALUES(seuil_alerte)
                    """,
                    (product_id, quantite, seuil_alerte),
                )
            else:
                cur.execute("UPDATE stocks SET quantite = %s WHERE id_produit = %s", (quantite, product_id))
            conn.commit()
            cur.execute("SELECT id_produit, quantite, seuil_alerte FROM stocks WHERE id_produit = %s", (product_id,))
            return serialize_value(cur.fetchone())
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    db = get_mongo_client()[db_name]
    prod = db.produits.find_one({"_id": product_id})
    if not prod:
        raise EntityNotFoundError(f"Produit #{product_id} introuvable.")

    if m == "references":
        existing = db.stocks.find_one({"_id": product_id}) or {"seuil_alerte": 10}
        new_seuil = seuil_alerte if seuil_alerte is not None else int(existing.get("seuil_alerte", 10))
        db.stocks.update_one(
            {"_id": product_id},
            {"$set": {"quantite": int(quantite), "seuil_alerte": int(new_seuil)}},
            upsert=True,
        )
        return {"id_produit": product_id, "quantite": int(quantite), "seuil_alerte": int(new_seuil)}

    existing_st = prod.get("stock") or {"seuil_alerte": 10}
    new_seuil = seuil_alerte if seuil_alerte is not None else int(existing_st.get("seuil_alerte", 10))
    db.produits.update_one(
        {"_id": product_id},
        {"$set": {"stock": {"quantite": int(quantite), "seuil_alerte": int(new_seuil)}}},
    )
    return {"id_produit": product_id, "quantite": int(quantite), "seuil_alerte": int(new_seuil)}


def delete_product(model: str, product_id: int, dataset: str = "10k") -> dict[str, Any]:
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=False)
        cur = conn.cursor()
        try:
            cur.execute("SELECT id_produit FROM produits WHERE id_produit = %s", (product_id,))
            if not cur.fetchone():
                raise EntityNotFoundError(f"Produit #{product_id} introuvable.")
            cur.execute("SELECT COUNT(*) FROM lignes_commande WHERE id_produit = %s", (product_id,))
            n_lines = int(cur.fetchone()[0])
            if n_lines > 0:
                raise EntityConflictError(
                    f"Suppression refusee : le produit #{product_id} apparait dans {n_lines} ligne(s) de commande."
                )
            cur.execute("DELETE FROM stocks WHERE id_produit = %s", (product_id,))
            cur.execute("DELETE FROM produits WHERE id_produit = %s", (product_id,))
            conn.commit()
            return {"deleted": True, "id_produit": product_id, "model": m, "database": db_name}
        except (EntityNotFoundError, EntityConflictError):
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    db = get_mongo_client()[db_name]
    if not db.produits.find_one({"_id": product_id}, {"_id": 1}):
        raise EntityNotFoundError(f"Produit #{product_id} introuvable.")
    if m == "references":
        n_lines = int(db.lignes_commande.count_documents({"id_produit": product_id}))
    else:
        n_lines = int(db.commandes.count_documents({"lignes_commande.id_produit": product_id}))
    if n_lines > 0:
        raise EntityConflictError(
            f"Suppression refusee : le produit #{product_id} apparait dans {n_lines} ligne(s)/commande(s)."
        )
    if m == "references":
        db.stocks.delete_one({"_id": product_id})
    db.produits.delete_one({"_id": product_id})
    return {"deleted": True, "id_produit": product_id, "model": m, "database": db_name}


# ============================================================
# COMMANDES (Lecture, detail, creation transactionnelle)
# ============================================================

def list_orders(
    model: str,
    dataset: str = "10k",
    statut: str | None = None,
    id_client: int | None = None,
    search_ville: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)
    page = max(1, page)
    page_size = max(1, min(page_size, 100))
    offset = (page - 1) * page_size
    ville_clean = (search_ville or "").strip()

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=True)
        cur = conn.cursor(dictionary=True)
        try:
            where: list[str] = []
            params: list[Any] = []
            if statut and statut in ORDER_STATUSES:
                where.append("c.statut = %s")
                params.append(statut)
            if id_client is not None:
                where.append("c.id_client = %s")
                params.append(id_client)
            if ville_clean:
                where.append("c.ville_livraison LIKE %s")
                params.append(f"%{ville_clean}%")
            where_sql = f"WHERE {' AND '.join(where)}" if where else ""
            # Pour 1M sans filtre, eviter un COUNT(*) plein scan lent
            if not where and "ecommerce" == db_name:
                cur.execute(
                    "SELECT TABLE_ROWS FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s AND TABLE_NAME='commandes'",
                    (db_name,),
                )
                total = int(cur.fetchone()["TABLE_ROWS"] or 0)
            else:
                cur.execute(f"SELECT COUNT(*) AS total FROM commandes c {where_sql}", tuple(params))
                total = int(cur.fetchone()["total"])
            cur.execute(
                f"""
                SELECT c.id_commande, c.id_client, cl.nom AS nom_client,
                       c.date_commande, c.statut, c.montant_total, c.ville_livraison,
                       pa.statut AS statut_paiement, pa.mode_paiement
                FROM commandes c
                JOIN clients cl ON c.id_client = cl.id_client
                LEFT JOIN paiements pa ON c.id_commande = pa.id_commande
                {where_sql}
                ORDER BY c.id_commande DESC
                LIMIT %s OFFSET %s
                """,
                tuple(params + [page_size, offset]),
            )
            items = [serialize_value(r) for r in cur.fetchall()]
            return {"model": m, "database": db_name, "total": total, "page": page, "page_size": page_size, "items": items}
        finally:
            cur.close()
            conn.close()

    db = get_mongo_client()[db_name]
    flt: dict[str, Any] = {}
    if statut and statut in ORDER_STATUSES:
        flt["statut"] = statut
    if id_client is not None:
        flt["id_client" if m == "references" else "client.id_client"] = id_client
    if ville_clean:
        flt["ville_livraison"] = {"$regex": re.escape(ville_clean), "$options": "i"}

    total = int(db.commandes.estimated_document_count() if not flt else db.commandes.count_documents(flt))
    docs = list(db.commandes.find(flt).sort("_id", -1).skip(offset).limit(page_size))

    if m == "references":
        client_ids = list({d["id_client"] for d in docs})
        order_ids = [d["_id"] for d in docs]
        clients_map = {c["_id"]: c.get("nom") for c in db.clients.find({"_id": {"$in": client_ids}}, {"nom": 1})}
        pay_map = {p["id_commande"]: p for p in db.paiements.find({"id_commande": {"$in": order_ids}})}
        items = [
            {
                "id_commande": d["_id"],
                "id_client": d["id_client"],
                "nom_client": clients_map.get(d["id_client"], "?"),
                "date_commande": serialize_value(d.get("date_commande")),
                "statut": d.get("statut"),
                "montant_total": serialize_value(d.get("montant_total")),
                "ville_livraison": d.get("ville_livraison"),
                "statut_paiement": pay_map[d["_id"]].get("statut") if d["_id"] in pay_map else None,
                "mode_paiement": pay_map[d["_id"]].get("mode_paiement") if d["_id"] in pay_map else None,
            }
            for d in docs
        ]
    else:
        items = [
            {
                "id_commande": d["_id"],
                "id_client": (d.get("client") or {}).get("id_client"),
                "nom_client": (d.get("client") or {}).get("nom"),
                "date_commande": serialize_value(d.get("date_commande")),
                "statut": d.get("statut"),
                "montant_total": serialize_value(d.get("montant_total")),
                "ville_livraison": d.get("ville_livraison"),
                "statut_paiement": (d.get("paiement") or {}).get("statut") if d.get("paiement") else None,
                "mode_paiement": (d.get("paiement") or {}).get("mode_paiement") if d.get("paiement") else None,
            }
            for d in docs
        ]
    return {"model": m, "database": db_name, "total": total, "page": page, "page_size": page_size, "items": items}


def get_order_detail(model: str, order_id: int, dataset: str = "10k") -> dict[str, Any]:
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=True)
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(
                """
                SELECT c.*, cl.nom AS client_nom, cl.email AS client_email, cl.ville AS client_ville
                FROM commandes c
                JOIN clients cl ON c.id_client = cl.id_client
                WHERE c.id_commande = %s
                """,
                (order_id,),
            )
            order = cur.fetchone()
            if not order:
                raise EntityNotFoundError(f"Commande #{order_id} introuvable dans MySQL.")
            cur.execute(
                """
                SELECT l.id_ligne, l.id_produit, p.nom AS nom_produit, l.quantite, l.prix_unitaire,
                       (l.quantite * l.prix_unitaire) AS sous_total
                FROM lignes_commande l
                JOIN produits p ON l.id_produit = p.id_produit
                WHERE l.id_commande = %s
                ORDER BY l.id_ligne ASC
                """,
                (order_id,),
            )
            lines = [serialize_value(r) for r in cur.fetchall()]
            cur.execute("SELECT * FROM paiements WHERE id_commande = %s", (order_id,))
            payment = serialize_value(cur.fetchone())
            return {
                "model": m,
                "database": db_name,
                "id_commande": order["id_commande"],
                "date_commande": serialize_value(order["date_commande"]),
                "statut": order["statut"],
                "montant_total": serialize_value(order["montant_total"]),
                "ville_livraison": order["ville_livraison"],
                "client": {
                    "id_client": order["id_client"],
                    "nom": order["client_nom"],
                    "email": order["client_email"],
                    "ville": order["client_ville"],
                },
                "lignes_commande": lines,
                "paiement": payment,
            }
        finally:
            cur.close()
            conn.close()

    db = get_mongo_client()[db_name]
    doc = db.commandes.find_one({"_id": order_id})
    if not doc:
        raise EntityNotFoundError(f"Commande #{order_id} introuvable dans MongoDB {m}.")

    if m == "references":
        client_doc = db.clients.find_one({"_id": doc["id_client"]}) or {}
        raw_lines = list(db.lignes_commande.find({"id_commande": order_id}).sort("_id", 1))
        pids = list({l["id_produit"] for l in raw_lines})
        prod_map = {p["_id"]: p.get("nom") for p in db.produits.find({"_id": {"$in": pids}}, {"nom": 1})}
        lines = [
            {
                "id_ligne": l["_id"],
                "id_produit": l["id_produit"],
                "nom_produit": prod_map.get(l["id_produit"], "?"),
                "quantite": l["quantite"],
                "prix_unitaire": serialize_value(l["prix_unitaire"]),
                "sous_total": round(int(l["quantite"]) * float(serialize_value(l["prix_unitaire"])), 2),
            }
            for l in raw_lines
        ]
        pay = db.paiements.find_one({"id_commande": order_id})
        payment = serialize_value(pay) if pay else None
        if payment and "_id" in payment:
            payment["id_paiement"] = payment.pop("_id")
        return {
            "model": m,
            "database": db_name,
            "id_commande": doc["_id"],
            "date_commande": serialize_value(doc.get("date_commande")),
            "statut": doc.get("statut"),
            "montant_total": serialize_value(doc.get("montant_total")),
            "ville_livraison": doc.get("ville_livraison"),
            "client": {
                "id_client": client_doc.get("_id", doc["id_client"]),
                "nom": client_doc.get("nom"),
                "email": client_doc.get("email"),
                "ville": client_doc.get("ville"),
            },
            "lignes_commande": lines,
            "paiement": payment,
        }

    # Embedded
    raw_lines = doc.get("lignes_commande") or []
    lines = [
        {
            "id_ligne": l["id_ligne"],
            "id_produit": l["id_produit"],
            "nom_produit": l.get("nom_produit"),
            "quantite": l["quantite"],
            "prix_unitaire": serialize_value(l["prix_unitaire"]),
            "sous_total": round(int(l["quantite"]) * float(serialize_value(l["prix_unitaire"])), 2),
        }
        for l in raw_lines
    ]
    return {
        "model": m,
        "database": db_name,
        "id_commande": doc["_id"],
        "date_commande": serialize_value(doc.get("date_commande")),
        "statut": doc.get("statut"),
        "montant_total": serialize_value(doc.get("montant_total")),
        "ville_livraison": doc.get("ville_livraison"),
        "client": serialize_value(doc.get("client")),
        "lignes_commande": lines,
        "paiement": serialize_value(doc.get("paiement")),
    }


def create_order(model: str, payload: dict[str, Any], dataset: str = "10k") -> dict[str, Any]:
    """Cree une commande complete (lignes + paiement optionnel + decrement stock) en transaction."""
    m = _validate_model(model)
    db_name = _target_db_name(m, dataset)
    id_client = int(payload["id_client"])
    ville_livraison = str(payload["ville_livraison"]).strip()
    statut = str(payload.get("statut", "PAYEE")).upper()
    if statut not in ORDER_STATUSES:
        raise ValueError("Statut commande invalide.")
    items_req = payload.get("items") or []
    if not items_req:
        raise ValueError("Une commande doit contenir au moins une ligne de produit.")
    mode_paiement = payload.get("mode_paiement")
    statut_paiement = payload.get("statut_paiement", "ACCEPTE")
    if mode_paiement:
        mode_paiement = str(mode_paiement).upper()
        if mode_paiement not in PAYMENT_MODES:
            raise ValueError("Mode de paiement invalide.")
        statut_paiement = str(statut_paiement).upper()
        if statut_paiement not in PAYMENT_STATUSES:
            raise ValueError("Statut de paiement invalide.")

    now = datetime.now().replace(microsecond=0)

    if m == "mysql":
        conn = get_mysql_connection(db_name, autocommit=False)
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT id_client FROM clients WHERE id_client = %s", (id_client,))
            if not cur.fetchone():
                raise EntityNotFoundError(f"Client #{id_client} introuvable.")

            resolved_lines = []
            total = Decimal("0.00")
            for item in items_req:
                pid = int(item["id_produit"])
                qty = int(item["quantite"])
                if qty <= 0:
                    raise ValueError("La quantite commandee doit etre > 0.")
                cur.execute(
                    """
                    SELECT p.id_produit, p.nom, p.prix, COALESCE(s.quantite, 0) AS stock_qty
                    FROM produits p LEFT JOIN stocks s ON p.id_produit = s.id_produit
                    WHERE p.id_produit = %s FOR UPDATE
                    """,
                    (pid,),
                )
                prod = cur.fetchone()
                if not prod:
                    raise EntityNotFoundError(f"Produit #{pid} introuvable.")
                if int(prod["stock_qty"]) < qty:
                    raise EntityConflictError(
                        f"Stock insuffisant pour '{prod['nom']}' (disponible : {prod['stock_qty']}, demande : {qty})."
                    )
                unit_price = _to_decimal2(prod["prix"])
                total += unit_price * qty
                resolved_lines.append((pid, qty, unit_price))

            cur.execute(
                """
                INSERT INTO commandes (id_client, date_commande, statut, montant_total, ville_livraison)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (id_client, now, statut, _to_decimal2(total), ville_livraison),
            )
            order_id = int(cur.lastrowid)
            for pid, qty, unit_price in resolved_lines:
                cur.execute(
                    "INSERT INTO lignes_commande (id_commande, id_produit, quantite, prix_unitaire) VALUES (%s, %s, %s, %s)",
                    (order_id, pid, qty, unit_price),
                )
                cur.execute(
                    "UPDATE stocks SET quantite = quantite - %s WHERE id_produit = %s",
                    (qty, pid),
                )
            if mode_paiement:
                cur.execute(
                    """
                    INSERT INTO paiements (id_commande, date_paiement, mode_paiement, montant, statut)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (order_id, now, mode_paiement, _to_decimal2(total), statut_paiement),
                )
            conn.commit()
            return get_order_detail(m, order_id, dataset)
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()

    client = get_mongo_client()
    db = client[db_name]

    def _tx(session):
        cli_doc = db.clients.find_one({"_id": id_client}, session=session)
        if not cli_doc:
            raise EntityNotFoundError(f"Client #{id_client} introuvable.")

        order_id = _next_mongo_id(db.commandes)
        total = Decimal("0.00")
        resolved_lines = []
        for item in items_req:
            pid = int(item["id_produit"])
            qty = int(item["quantite"])
            if qty <= 0:
                raise ValueError("La quantite commandee doit etre > 0.")
            prod = db.produits.find_one({"_id": pid}, session=session)
            if not prod:
                raise EntityNotFoundError(f"Produit #{pid} introuvable.")
            if m == "references":
                st_doc = db.stocks.find_one({"_id": pid}, session=session) or {"quantite": 0}
                avail = int(st_doc.get("quantite", 0))
            else:
                avail = int((prod.get("stock") or {}).get("quantite", 0))
            if avail < qty:
                raise EntityConflictError(
                    f"Stock insuffisant pour '{prod['nom']}' (disponible : {avail}, demande : {qty})."
                )
            unit_price = _to_decimal2(prod["prix"].to_decimal() if isinstance(prod["prix"], Decimal128) else prod["prix"])
            total += unit_price * qty
            resolved_lines.append((prod, qty, unit_price))

        if m == "references":
            db.commandes.insert_one({
                "_id": order_id,
                "id_client": id_client,
                "date_commande": now,
                "statut": statut,
                "montant_total": Decimal128(_to_decimal2(total)),
                "ville_livraison": ville_livraison,
            }, session=session)
            next_lid = _next_mongo_id(db.lignes_commande)
            for idx, (prod, qty, unit_price) in enumerate(resolved_lines):
                db.lignes_commande.insert_one({
                    "_id": next_lid + idx,
                    "id_commande": order_id,
                    "id_produit": prod["_id"],
                    "quantite": qty,
                    "prix_unitaire": Decimal128(unit_price),
                }, session=session)
                db.stocks.update_one({"_id": prod["_id"]}, {"$inc": {"quantite": -qty}}, session=session)
            if mode_paiement:
                next_pay_id = _next_mongo_id(db.paiements)
                db.paiements.insert_one({
                    "_id": next_pay_id,
                    "id_commande": order_id,
                    "date_paiement": now,
                    "mode_paiement": mode_paiement,
                    "montant": Decimal128(_to_decimal2(total)),
                    "statut": statut_paiement,
                }, session=session)
        else:
            # Determine next unique embedded line_id / paiement_id
            last_line = list(db.commandes.aggregate([
                {"$unwind": "$lignes_commande"},
                {"$group": {"_id": None, "max_id": {"$max": "$lignes_commande.id_ligne"}}},
            ], session=session))
            next_lid = int(last_line[0]["max_id"]) + 1 if last_line and last_line[0]["max_id"] else 1
            emb_lines = []
            for idx, (prod, qty, unit_price) in enumerate(resolved_lines):
                emb_lines.append({
                    "id_ligne": next_lid + idx,
                    "id_produit": prod["_id"],
                    "id_categorie": prod["id_categorie"],
                    "nom_produit": prod["nom"],
                    "quantite": qty,
                    "prix_unitaire": Decimal128(unit_price),
                })
                db.produits.update_one({"_id": prod["_id"]}, {"$inc": {"stock.quantite": -qty}}, session=session)

            emb_payment = None
            if mode_paiement:
                last_pay = list(db.commandes.aggregate([
                    {"$match": {"paiement": {"$type": "object"}}},
                    {"$group": {"_id": None, "max_id": {"$max": "$paiement.id_paiement"}}},
                ], session=session))
                next_pid = int(last_pay[0]["max_id"]) + 1 if last_pay and last_pay[0]["max_id"] else 1
                emb_payment = {
                    "id_paiement": next_pid,
                    "date_paiement": now,
                    "mode_paiement": mode_paiement,
                    "montant": Decimal128(_to_decimal2(total)),
                    "statut": statut_paiement,
                }
            db.commandes.insert_one({
                "_id": order_id,
                "client": cli_doc,
                "date_commande": now,
                "statut": statut,
                "montant_total": Decimal128(_to_decimal2(total)),
                "ville_livraison": ville_livraison,
                "lignes_commande": emb_lines,
                "paiement": emb_payment,
            }, session=session)
        return order_id

    with client.start_session() as session:
        order_id = session.with_transaction(_tx)
    return get_order_detail(m, int(order_id), dataset)

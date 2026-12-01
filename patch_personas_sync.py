content = open("main.py", "r", encoding="utf-8").read()

endpoint = """
import json as _json

@app.get("/personas-sync")
async def get_personas_sync(authorization: str = Header(None)):
    if not sb: return []
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401)
    r = sb.table("personas").select("*").eq("user_id", uid).execute()
    result = []
    for row in (r.data or []):
        p = row.get("data") or {}
        if isinstance(p, str):
            try: p = _json.loads(p)
            except: p = {}
        p["_db_id"] = row["id"]
        result.append(p)
    return result

@app.post("/personas-sync")
async def post_personas_sync(request: Request, authorization: str = Header(None)):
    if not sb: raise HTTPException(503)
    token = (authorization or "").replace("Bearer ","").strip()
    user = sb.auth.get_user(token)
    uid = user.user.id if user and user.user else None
    if not uid: raise HTTPException(401)
    personas = await request.json()
    for p in personas:
        name = p.get("name","")
        if not name: continue
        existing = sb.table("personas").select("id").eq("user_id", uid).eq("name", name).execute()
        if existing.data:
            sb.table("personas").update({"data": p}).eq("id", existing.data[0]["id"]).execute()
        else:
            sb.table("personas").insert({"user_id": uid, "name": name, "data": p}).execute()
    return {"ok": True}
"""

content += endpoint
open("main.py", "w", encoding="utf-8").write(content)
print("Done.")

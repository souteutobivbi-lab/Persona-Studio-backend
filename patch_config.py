content = open("main.py", "r", encoding="utf-8").read()

endpoint = """
@app.get("/config")
async def get_config():
    return {
        "supabase_url": SUPABASE_URL or "",
        "supabase_anon_key": os.environ.get("SUPABASE_ANON_KEY") or SUPABASE_KEY or ""
    }
"""

content += endpoint
open("main.py", "w", encoding="utf-8").write(content)
print("Done.")

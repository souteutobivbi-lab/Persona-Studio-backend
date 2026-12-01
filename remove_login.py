content = open("static/index.html", encoding="utf-8").read()

# Remove login overlay
start = content.find("<!-- LOGIN OVERLAY -->")
end = content.find("</div>", content.find("Create account")) + 6
if start >= 0 and end > start:
    content = content[:start] + content[end:]
    print("Login overlay removed: OK")
else:
    print("NOT FOUND")

open("static/index.html", "w", encoding="utf-8").write(content)

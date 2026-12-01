content = open("static/index.html", encoding="utf-8").read()
i = content.find("openStudio")
print(content[i-100:i+200])

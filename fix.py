path = r'D:/Project/Yanka/frontend/src/App.css'
with open(path, encoding='utf-8') as file:
    s = file.read()
old = ':root {\n  --font-sans: "Google Sans", system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;\n  font-family: var(--font-sans);'
new = ':root {\n  --font-sans: "Google Sans", system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;\n  --accent-contrast: #ffffff;\n  font-family: var(--font-sans);'
if old in s:
    s = s.replace(old, new)
    with open(path, 'w', encoding='utf-8') as file:
        file.write(s)
    print('ok')
else:
    print('no')

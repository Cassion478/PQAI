with open('ui/app.py', 'r', encoding='utf-8') as f:
    text = f.read()

text = text.replace('from ui.components.sql import render_sql_tab', 'from ui.components.sql import render_sql_tab\nfrom ui.components.personal import render_personal_tab')
text = text.replace('    elif page == "router":\n        render_router_tab(client, session_id=session_id)', '    elif page == "router":\n        render_router_tab(client, session_id=session_id)\n    elif page == "personal":\n        render_personal_tab(client)')

with open('ui/app.py', 'w', encoding='utf-8') as f:
    f.write(text)

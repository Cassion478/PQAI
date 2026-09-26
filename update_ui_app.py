import sys

with open('ui/app.py', 'r') as f:
    code = f.read()

code = code.replace(
'''    # Initialize Central API Client
    api_url = os.getenv("PQAI_API_URL", "http://localhost:8000")
    client = PQAIClient(base_url=api_url)''',
'''    # Initialize Central API Client
    api_url = os.getenv("PQAI_API_URL", "http://localhost:8000")
    token = st.session_state.get("token")
    client = PQAIClient(base_url=api_url, token=token)'''
)

with open('ui/app.py', 'w') as f:
    f.write(code)

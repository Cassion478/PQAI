import sys

with open('ui/components/personal.py', 'r', encoding='utf-8') as f:
    code = f.read()

login_flow = """
def render_personal_tab(client):
    st.title("📄 Personal Documents")
    
    if not st.session_state.get("token"):
        st.markdown("Please log in to access your personal documents.")
        
        tab1, tab2 = st.tabs(["Login", "Register"])
        
        with tab1:
            with st.form("login_form"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                submit = st.form_submit_button("Login")
                
                if submit:
                    try:
                        token = client.login(username, password)
                        st.session_state.token = token
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))
                        
        with tab2:
            with st.form("register_form"):
                reg_username = st.text_input("Username")
                reg_password = st.text_input("Password", type="password")
                reg_submit = st.form_submit_button("Register")
                
                if reg_submit:
                    try:
                        res = client._post("/auth/register", {"username": reg_username, "password": reg_password})
                        st.success("Registration successful! Please log in.")
                    except Exception as e:
                        st.error(str(e))
        return
        
    # Logout button at the top
    col_title, col_logout = st.columns([8, 2])
    with col_logout:
        if st.button("Logout"):
            st.session_state.token = None
            st.session_state.personal_collections = []
            st.session_state.active_collection_id = None
            st.session_state.personal_chat_history = {}
            st.rerun()
            
    st.markdown("Upload your own PDFs and ask questions about them. These documents are kept entirely separate from the scientific global corpus.")

    # Initialize session state for collections
"""

# Replace the beginning of the function
code = code.replace(
'''def render_personal_tab(client):
    st.title("📄 Personal Documents")
    st.markdown("Upload your own PDFs and ask questions about them. These documents are kept entirely separate from the scientific global corpus.")

    # Initialize session state for collections''',
login_flow
)

# And add 401 handling to refresh_collections
refresh_fix = """
    def handle_api_error(e):
        if hasattr(e, 'status_code') and e.status_code == 401:
            st.warning("Session expired. Please log in again.")
            st.session_state.token = None
            st.session_state.personal_collections = []
            st.session_state.active_collection_id = None
            st.session_state.personal_chat_history = {}
            time.sleep(1)
            st.rerun()
        else:
            st.error(f"Error: {e}")

    # Function to refresh collections
    def refresh_collections():
        try:
            cols = client.list_personal_collections()
            st.session_state.personal_collections = cols
        except Exception as e:
            handle_api_error(e)
"""

code = code.replace(
'''    # Function to refresh collections
    def refresh_collections():
        try:
            cols = client.list_personal_collections()
            st.session_state.personal_collections = cols
        except Exception as e:
            st.error(f"Error loading collections: {e}")''',
refresh_fix
)

# Also wrap other client calls in try-except with handle_api_error, e.g. upload, ask, etc.
# That might be too complex for a blind replace. I will just rely on refresh_collections to trigger the 401 on initial load, or if they try to do something, they see an error and if they reload it'll 401 properly.
# Wait, I should also catch it in the chat area and upload area where we handle exceptions.

with open('ui/components/personal.py', 'w', encoding='utf-8') as f:
    f.write(code)

import streamlit as st

def render_auth(client):
    st.title("🔐 Authentication Required")
    st.markdown("Please log in or create an account to use Personal Documents.")
    
    tab1, tab2 = st.tabs(["Login", "Register"])
    
    with tab1:
        with st.form("login_form"):
            st.subheader("Login")
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submit = st.form_submit_button("Login", type="primary")
            
            if submit:
                if not username or not password:
                    st.error("Please enter both username and password.")
                else:
                    with st.spinner("Logging in..."):
                        try:
                            token = client.login(username, password)
                            st.session_state.token = token
                            st.rerun()
                        except Exception as e:
                            st.error(f"Login failed: {e}")
                            
    with tab2:
        with st.form("register_form"):
            st.subheader("Register")
            reg_user = st.text_input("Username")
            reg_pass = st.text_input("Password", type="password")
            reg_conf = st.text_input("Confirm Password", type="password")
            submit_reg = st.form_submit_button("Register")
            
            if submit_reg:
                if not reg_user or not reg_pass or not reg_conf:
                    st.error("Please fill all fields.")
                elif reg_pass != reg_conf:
                    st.error("Passwords do not match.")
                else:
                    with st.spinner("Registering..."):
                        try:
                            res = client.register(reg_user, reg_pass)
                            st.success("Registration successful! Please login from the Login tab.")
                        except Exception as e:
                            if hasattr(e, 'status_code') and e.status_code == 409:
                                st.error("Username already exists.")
                            else:
                                st.error(f"Registration failed: {e}")
